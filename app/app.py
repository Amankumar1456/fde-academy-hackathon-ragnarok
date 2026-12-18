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
from fastapi.responses import HTMLResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import router  # noqa: E402
import telemetry  # noqa: E402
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
    return {"ok": True, "commit": os.environ.get("RENDER_GIT_COMMIT", "")[:7] or "local", **store.describe(),
            "embeddings": "on" if docs._emb.get("matrix") is not None else ("failed" if docs._emb.get("failed") else "off/loading")}


@app.get("/", response_class=HTMLResponse)
def home():
    page = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "index.html")
    if os.path.exists(page):
        return open(page, encoding="utf-8").read()
    return '<p>LaneSure claims desk assistant. Try it at <a href="/docs">/docs</a>.</p>'


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
