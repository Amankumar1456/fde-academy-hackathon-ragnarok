"""LaneSure claims desk assistant: POST /ask (contract in hackathon/API.md).

Pipeline: guards (refuse, check role and ownership) -> route by what the question asks -> database tools,
calculation engine or clause retrieval -> reply with value and clause-level sources -> mask the reply.

Run from the repository folder:  python app/app.py   (serves http://127.0.0.1:8000/ask, docs at /docs)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contextvars  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from concurrent.futures import TimeoutError as FuturesTimeout  # noqa: E402

from fastapi import FastAPI, Response  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import time  # noqa: E402

import router  # noqa: E402
import telemetry  # noqa: E402
import tracing  # noqa: E402
from guards import mask_text  # noqa: E402

app = FastAPI(title="LaneSure claims desk assistant")


class User(BaseModel):
    id: str
    role: str


class Ask(BaseModel):
    question: str
    user: User
    conversation_id: str | None = None


POOL = ThreadPoolExecutor(max_workers=8)


@app.on_event("startup")
def warm_up():
    """Load the embedding model and chunk vectors in the background, so the first question does not pay for it."""
    import threading

    import docs
    threading.Thread(target=docs._load_embeddings, daemon=True).start()
HARD_LIMIT_S = telemetry.BUDGET_S + 8  # the contract allows 60 s per answer; never get close to it


@app.post("/ask")
def ask(req: Ask, response: Response):
    user = {"id": req.user.id.strip(), "role": req.user.role.strip().lower()}
    ok, retry = telemetry.allow(user["id"])
    if not ok:  # rate limit: one user (or everyone together) asking faster than the desk allows
        return JSONResponse(status_code=429, headers={"Retry-After": str(retry)},
                            content={"answer": f"Too many questions in a minute. Please wait {retry} seconds and ask again.",
                                     "value": None, "sources": [], "refused": True})
    rec = telemetry.start(user)
    timed_out = False
    try:
        ctx = contextvars.copy_context()  # carries the request's budget and counters into the worker thread
        out = POOL.submit(ctx.run, router.handle, req.question, user, req.conversation_id).result(timeout=HARD_LIMIT_S)
    except FuturesTimeout:
        timed_out = True
        out = {"answer": "I couldn't confirm this within the time limit, so I won't guess. Please ask again, or ask the desk.",
               "value": None, "sources": [], "refused": False, "_route": "timeout"}
    except Exception as e:  # never return a 500 to the desk; say what failed instead
        print(f"error {rec.id}: {type(e).__name__}: {e}")
        out = {"answer": "Sorry, I could not work that out. Please try again or ask the desk.", "value": None,
               "sources": [], "refused": False, "_route": "error"}
    route = out.pop("_route", "unknown")
    out["answer"] = mask_text(out.get("answer", ""), user["role"])
    if isinstance(out.get("value"), str):
        out["value"] = mask_text(out["value"], user["role"])
    audit = telemetry.finish(rec, req.question, out, route, timed_out)
    tracing.trace(audit, req.question, out, rec.start, time.time())
    response.headers["X-Confidence"] = audit["confidence"]
    response.headers["X-Review"] = "queued" if audit["queued_for_review"] else "none"
    response.headers["X-Request-Id"] = rec.id  # the body keeps the contract in hackathon/API.md exactly
    response.headers["X-Route"] = route
    response.headers["X-Latency-Ms"] = str(audit["latency_ms"])
    return out


@app.get("/metrics")
def metrics():
    """Latency p50/p95 per route, model calls, cache hits, tokens and cost since the service started."""
    return telemetry.metrics()


@app.get("/health")
def health():
    """Which storage the service is using right now (hosted or local fallback). Shows no keys."""
    import docs
    import store
    return {"ok": True, "commit": telemetry.CODE_VERSION, "data_version": telemetry.DATA_VERSION, **store.describe(),
            "embeddings": "on" if docs._emb.get("matrix") is not None else ("failed" if docs._emb.get("failed") else "off/loading")}


@app.get("/review")
def review(user_id: str = ""):
    """The review queue: answers a person should check (time-budget fallbacks, errors, planted instructions,
    unreadable sources, questions no document answers). Claims Managers only; questions are stored masked."""
    import db
    st = db.staff(user_id.strip()) if user_id else None
    if not st or st.get("role") != "claims_manager":
        return JSONResponse(status_code=403, content={"detail": "The review queue is for Claims Managers."})
    items = telemetry.review_items()
    return {"open": sum(i["status"] == "open" for i in items), "items": items,
            "note": "Held in memory and in app/review_queue.jsonl; cleared when the service restarts."}


def _is_manager(user_id):
    import db
    st = db.staff(user_id.strip()) if user_id else None
    return bool(st and st.get("role") == "claims_manager")


@app.get("/audit/export")
def audit_export(user_id: str = "", format: str = "jsonl"):
    """Download the audit trail (masked; no question text) for compliance review. Claims Managers only."""
    if not _is_manager(user_id):
        return JSONResponse(status_code=403, content={"detail": "The audit export is for Claims Managers."})
    rows = telemetry.audit_records()
    if format == "csv":
        import csv
        import io
        cols = ["ts", "request_id", "role", "user", "route", "refused", "confidence", "queued_for_review", "sources", "models",
                "llm_calls", "cache_hits", "tokens_in", "tokens_out", "latency_ms", "timed_out", "code_version", "data_version"]
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(cols)
        for r in rows:
            w.writerow([("; ".join(r.get(c) or []) if isinstance(r.get(c), list) else r.get(c)) for c in cols])
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=lanesure_audit.csv"})
    body = "\n".join(__import__("json").dumps(r, ensure_ascii=False) for r in rows) + "\n"
    return Response(body, media_type="application/x-ndjson",
                    headers={"Content-Disposition": "attachment; filename=lanesure_audit.jsonl"})


def _page(name, fallback):
    page = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", name)
    return open(page, encoding="utf-8").read() if os.path.exists(page) else fallback


@app.get("/", response_class=HTMLResponse)
def home():
    return _page("index.html", '<p>LaneSure claims desk assistant. Try it at <a href="/docs">/docs</a>.</p>')


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    return _page("dashboard.html", '<p>Dashboard unavailable. See <a href="/metrics">/metrics</a>.</p>')


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
