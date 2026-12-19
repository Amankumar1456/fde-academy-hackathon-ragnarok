"""Optional LangSmith tracing: one run per /ask with the route, query plan, sources, models, tokens and latency.

On only when LANGSMITH_API_KEY is set (LANGSMITH_TRACING not "false"). Runs are posted in a background thread over
plain HTTPS (no extra dependency), with a short timeout; a failure is logged once and never affects an answer.
Questions and answers are masked (phone, email, Aadhaar) before they leave the service.
"""
import datetime
import json
import os
import threading
import urllib.request
import uuid

from guards import mask_text

KEY = os.environ.get("LANGSMITH_API_KEY", "") or os.environ.get("LANGCHAIN_API_KEY", "")
ON = bool(KEY) and os.environ.get("LANGSMITH_TRACING", "true").lower() not in ("false", "0", "off")
ENDPOINT = (os.environ.get("LANGSMITH_ENDPOINT") or "https://api.smith.langchain.com").rstrip("/")
PROJECT = os.environ.get("LANGSMITH_PROJECT", "lanesure-claims-desk")
_warned = []


def _iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat()


def _post(payload):
    try:
        req = urllib.request.Request(f"{ENDPOINT}/runs", data=json.dumps(payload, default=str).encode(), method="POST",
                                     headers={"x-api-key": KEY, "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read()
    except Exception as e:
        if not _warned:
            _warned.append(1)
            print(f"tracing off for this run: {type(e).__name__}")


def trace(rec, question, out, started, ended):
    """Send one run for a finished /ask request. `rec` is the audit record from telemetry.finish."""
    if not ON:
        return
    payload = {
        "id": str(uuid.uuid4()), "name": f"ask:{rec['route']}", "run_type": "chain", "session_name": PROJECT,
        "start_time": _iso(started), "end_time": _iso(ended),
        "inputs": {"question": mask_text(question, "customer"), "role": rec["role"]},
        "outputs": {"answer": mask_text(out.get("answer", ""), "customer"), "value": out.get("value"),
                    "sources": out.get("sources", []), "refused": out.get("refused")},
        "extra": {"metadata": {k: rec.get(k) for k in ("request_id", "route", "plan", "models", "llm_calls", "cache_hits",
                                                        "tokens_in", "tokens_out", "latency_ms", "timed_out",
                                                        "queued_for_review", "code_version", "data_version")}},
        "tags": [rec["route"], rec["role"]] + (["review"] if rec.get("queued_for_review") else []),
    }
    threading.Thread(target=_post, args=(payload,), daemon=True).start()
