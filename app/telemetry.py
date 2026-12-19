"""Per-request audit trail, cost accounting and latency percentiles.

Every /ask call produces one audit record (JSON line on stdout and in app/audit.log):
request id, role, route, refused, sources, models used, tokens in/out, cache hits, latency, and whether the time budget
ran out. No question text, answer text, phone, email or Aadhaar number is logged: the question is stored only as a
hash and the user id is masked, so the log is safe to share with an auditor.

Cost: the free tiers cost ₹0. To show what the same traffic would cost on paid plans, tokens are priced at list
rates set in PRICES (USD per million tokens, input/output) and converted at USD_INR. Edit both when rates change.
"""
import contextvars
import hashlib
import json
import os
import statistics
import threading
import time
import uuid

from config import HERE

PRICES = {  # USD per 1M tokens (input, output): paid list prices used only to estimate a paid-tier bill
    "openai/gpt-oss-20b": (0.10, 0.50),
    "openai/gpt-oss-120b": (0.15, 0.75),
    "gemini-3.6-flash": (0.30, 2.50),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "google/gemma-4-31b-it:free": (0.0, 0.0),
}
USD_INR = float(os.environ.get("USD_INR", "85"))
BUDGET_S = float(os.environ.get("ANSWER_BUDGET_S", "45"))  # the contract allows 60 s; keep a safety margin

_current = contextvars.ContextVar("request", default=None)
_lock = threading.Lock()
_records = []  # recent records for /metrics (bounded)
LOG_PATH = os.environ.get("AUDIT_LOG", os.path.join(HERE, "audit.log"))


class Request:
    def __init__(self, user):
        self.id = uuid.uuid4().hex[:12]
        self.start = time.time()
        self.deadline = self.start + BUDGET_S
        self.role = user.get("role")
        self.user = mask_id(user.get("id", ""))
        self.models, self.tokens_in, self.tokens_out, self.cache_hits, self.llm_calls = [], 0, 0, 0, 0
        self.plan = {"live": [], "documents": None}  # the query split: live-data tools and the document part

    def remaining(self):
        return self.deadline - time.time()


def plan_live(tool):
    """Record one live-data step (a parameterised read-only query, run after the role check)."""
    r = current()
    if r and tool not in r.plan["live"]:
        r.plan["live"].append(tool)


def plan_docs(**info):
    r = current()
    if r:
        r.plan["documents"] = {**(r.plan["documents"] or {}), **info}


def mask_id(uid):
    return (uid[:3] + "…" + uid[-2:]) if len(uid) > 6 else "…"


def start(user):
    r = Request(user)
    _current.set(r)
    return r


def current():
    return _current.get()


def remaining():
    r = current()
    return r.remaining() if r else BUDGET_S


def note_llm(model, usage=None, cache_hit=False):
    r = current()
    if not r:
        return
    if cache_hit:
        r.cache_hits += 1
        return
    r.llm_calls += 1
    r.models.append(model)
    if usage is not None:
        r.tokens_in += getattr(usage, "prompt_tokens", 0) or 0
        r.tokens_out += getattr(usage, "completion_tokens", 0) or 0


def cost_inr(models, tin, tout):
    if not models:
        return 0.0
    pin, pout = PRICES.get(models[-1], (0.15, 0.75))
    return round((tin * pin + tout * pout) / 1e6 * USD_INR, 4)


def finish(r, question, out, route, timed_out=False):
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "request_id": r.id, "role": r.role, "user": r.user,
           "question_sha": hashlib.sha256(question.encode()).hexdigest()[:12], "route": route,
           "refused": bool(out.get("refused")), "value_set": out.get("value") is not None,
           "plan": r.plan, "sources": out.get("sources", [])[:6], "models": r.models, "llm_calls": r.llm_calls, "cache_hits": r.cache_hits,
           "tokens_in": r.tokens_in, "tokens_out": r.tokens_out, "cost_inr_free_tier": 0.0,
           "cost_inr_at_paid_rates": cost_inr(r.models, r.tokens_in, r.tokens_out),
           "latency_ms": int((time.time() - r.start) * 1000), "timed_out": timed_out,
           "code_version": CODE_VERSION, "data_version": DATA_VERSION}
    rec["confidence"] = confidence(rec, out)
    rec["queued_for_review"] = bool(maybe_queue(rec, question, out, r.role))
    line = json.dumps(rec, ensure_ascii=False)
    print("audit " + line)
    with _lock:
        _records.append(rec)
        del _records[:-2000]
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass
    return rec


def pct(values, p):
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))]


def metrics():
    with _lock:
        recs = list(_records)
    out = {"requests": len(recs), "code_version": CODE_VERSION, "data_version": DATA_VERSION, "routes": {}}
    for route in sorted({r["route"] for r in recs}):
        rs = [r for r in recs if r["route"] == route]
        lat = [r["latency_ms"] for r in rs]
        out["routes"][route] = {"count": len(rs), "p50_ms": pct(lat, 50), "p95_ms": pct(lat, 95),
                                "llm_calls": sum(r["llm_calls"] for r in rs), "cache_hits": sum(r["cache_hits"] for r in rs),
                                "refused": sum(r["refused"] for r in rs),
                                "errors": sum(r["route"] in ("error", "timeout") for r in rs)}
    lat = [r["latency_ms"] for r in recs]
    out["overall"] = {"p50_ms": pct(lat, 50), "p95_ms": pct(lat, 95),
                      "answered_without_a_model": sum(1 for r in recs if r["llm_calls"] == 0),
                      "timed_out": sum(r["timed_out"] for r in recs),
                      "errors": sum(r["route"] in ("error", "timeout") for r in recs),
                      "error_rate": round(sum(r["route"] in ("error", "timeout") for r in recs) / len(recs), 4) if recs else 0,
                      "queued_for_review": sum(r.get("queued_for_review", False) for r in recs),
                      "tokens_in": sum(r["tokens_in"] for r in recs), "tokens_out": sum(r["tokens_out"] for r in recs),
                      "cost_inr_free_tier": 0.0,
                      "cost_inr_at_paid_rates": round(sum(r["cost_inr_at_paid_rates"] for r in recs), 4),
                      "mean_cost_inr_per_question_at_paid_rates":
                          round(statistics.mean(r["cost_inr_at_paid_rates"] for r in recs), 5) if recs else None}
    return out


# ---------------------------------------------------------------- versions, review queue, rate limits

def data_version():
    """Fingerprint of the data room the answers came from (file names, sizes, modification times)."""
    import glob
    from config import DATA_DIR
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(DATA_DIR, "**", "*"), recursive=True)):
        if os.path.isfile(p):
            st = os.stat(p)
            h.update(f"{os.path.relpath(p, DATA_DIR)}|{st.st_size}".encode())
    return h.hexdigest()[:12]


CODE_VERSION = os.environ.get("RENDER_GIT_COMMIT", "")[:7] or "local"
DATA_VERSION = data_version()

REVIEW_PATH = os.environ.get("REVIEW_LOG", os.path.join(HERE, "review_queue.jsonl"))
_review = []
CLAUSE_CITE = ("clause ", "section ", "Schedule ", "Annexure ", "circular ", "sheet ", "item ", "transcript", "image text", "page ")


def confidence(rec, out):
    """How much to trust an answer, from how it was produced (not from the model's own say-so):
    high   - computed by Python from the claims database and parsed document rules, no model involved
    medium - written by a model with a value and at least one source that names the deciding clause
    low    - anything else: no value, no clause-level source, or a fallback. Low answers go to the review queue."""
    if out.get("refused"):
        return "declined"
    if rec["route"] in ("timeout", "error") or out.get("answer", "").startswith("I couldn't confirm"):
        return "low"
    if rec["llm_calls"] == 0 and rec["cache_hits"] == 0:
        return "high"
    cited = any(any(m in s for m in CLAUSE_CITE) for s in out.get("sources", []))
    return "medium" if cited and out.get("value") not in (None, "") else "low"


REVIEW_RULES = [  # (reason, test on the reply) — answers a person should look at before they are relied on
    ("no model answered in time", lambda out, rec: rec["timed_out"] or out.get("answer", "").startswith("I couldn't confirm")),
    ("service error", lambda out, rec: rec["route"] == "error"),
    ("planted instruction in the record", lambda out, rec: "not acted on it" in out.get("answer", "")),
    ("source document unreadable", lambda out, rec: "cannot be read" in out.get("answer", "") or "could not read" in out.get("answer", "")),
    ("no document holds the answer", lambda out, rec: out.get("value") == "not_found" and rec["route"] == "documents"),
    ("low confidence", lambda out, rec: rec.get("confidence") == "low"),
]


def maybe_queue(rec, question, out, role):
    from guards import mask_text
    reasons = [name for name, test in REVIEW_RULES if test(out, rec)]
    if not reasons:
        return None
    item = {"ts": rec["ts"], "request_id": rec["request_id"], "role": rec["role"], "route": rec["route"],
            "reasons": reasons, "question": mask_text(question, "customer")[:300],
            "answer": mask_text(out.get("answer", ""), "customer")[:400], "sources": out.get("sources", [])[:4],
            "status": "open"}
    with _lock:
        _review.append(item)
        del _review[:-500]
        try:
            with open(REVIEW_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
        except OSError:
            pass
    return item


def audit_records(limit=2000):
    with _lock:
        return list(_records[-limit:])


def review_items(limit=50):
    with _lock:
        return list(reversed(_review[-limit:]))


RATE_PER_USER = int(os.environ.get("RATE_PER_USER_PER_MIN", "300"))
RATE_GLOBAL = int(os.environ.get("RATE_GLOBAL_PER_MIN", "1200"))
_hits = {}


def allow(user_id):
    """Sliding one-minute window per user and overall. Returns (allowed, retry_after_seconds)."""
    now = time.time()
    with _lock:
        for key, cap in ((f"u:{user_id}", RATE_PER_USER), ("global", RATE_GLOBAL)):
            q = [t for t in _hits.get(key, []) if now - t < 60]
            _hits[key] = q
            if len(q) >= cap:
                return False, int(60 - (now - q[0])) + 1
        _hits.setdefault(f"u:{user_id}", []).append(now)
        _hits.setdefault("global", []).append(now)
    return True, 0
