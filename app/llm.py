"""Model calls through the LLM_CHAIN fallback list (base_url|model|KEY_ENV_NAME), tried in order.

Free tiers are small (hackathon/TOOLS.md: Groq allows 10 requests a minute and 100 a day per model), so:
- answers are cached (Upstash Redis when configured, else local files; see store.py) under a hash of the STABLE part
  of the prompt: the question and the document clauses. Live data from the claims database is passed separately as
  `live`; each cache entry records which live fields it used and a fingerprint of their values. A hit is served only
  when the live values fetched for this turn are identical; otherwise the model is asked again with fresh values, so
  a follow-up turn never replays a stale status or amount;
- a per-minute limit (429) waits and retries the same model;
- a per-day limit, or a model id that no longer exists, takes that model out of the chain for the rest of the run.
"""
import hashlib
import json
import os
import re
import time

from openai import OpenAI

import store
import telemetry
from config import MODELS

_clients = {}
_dead = {}  # model -> time it was taken out of the chain
DAILY = re.compile(r"per day|tokens per day|requests per day|\bRPD\b|\bTPD\b|daily|quota", re.I)


def available():
    return any(k == "NONE" or os.environ.get(k) for _, _, k in MODELS) and not os.environ.get("LLM_MOCK")


def cache_key(system, user, json_mode):
    return "llm:" + hashlib.sha256(f"{json_mode}\n{system}\n{user}".encode("utf-8")).hexdigest()[:24]


def fingerprint(live):
    return hashlib.sha256(json.dumps(live or {}, sort_keys=True, default=str).encode()).hexdigest()[:16]


def chat(system, user, max_tokens=500, json_mode=False, live=None):
    """Return the first model's reply text, or None when no model answers.
    `live` holds values fetched from the claims database for this turn; they are volatile and never trusted from cache."""
    if os.environ.get("LLM_MOCK"):
        return None
    key = cache_key(system, user, json_mode)
    fp = fingerprint(live)
    hit = store.CACHE.get(key)
    if hit and hit.get("live_fp", fingerprint(None)) == fp:
        telemetry.note_llm(hit.get("model"), cache_hit=True)
        return hit["text"]
    prompt = user + (f"\n\nLIVE DATA fetched from the claims database for this turn (current values):\n"
                     f"{json.dumps(live, default=str)}" if live else "")
    for base_url, model, key_env in MODELS:
        api_key = os.environ.get(key_env, "") if key_env != "NONE" else "none"
        if not api_key or time.time() - _dead.get(model, 0) < 3600:
            continue
        text = None
        for attempt in range(3):  # per-minute limits: wait and retry before moving down the chain
            if telemetry.remaining() < MIN_CALL_S:  # SLA: no new call that could overrun the answer budget
                return None
            text = _call(base_url, model, api_key, system, prompt, max_tokens, json_mode, attempt)
            if text != "RETRY":
                break
            wait = 4 * (attempt + 1)
            if telemetry.remaining() < wait + MIN_CALL_S:
                break
            time.sleep(wait)
        if text and text != "RETRY":
            store.CACHE.set(key, {"model": model, "text": text, "live_fields": sorted(live or {}), "live_fp": fp})
            return text
    return None


MIN_CALL_S = 8  # do not start a model call with less time than this left in the answer budget


def _call(base_url, model, key, system, user, max_tokens, json_mode, attempt):
    """One request. Returns the text, "RETRY" on a per-minute limit, or None to move down the chain."""
    try:
        client = _clients.setdefault(base_url + key[:6], OpenAI(base_url=base_url, api_key=key, timeout=25, max_retries=0))
        kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
        if "gpt-oss" in model:  # a reasoning model: keep its thinking short so the answer fits the token budget
            kwargs["reasoning_effort"] = "low"
            max_tokens = max(max_tokens, 1200)
        out = client.with_options(timeout=max(5.0, min(25.0, telemetry.remaining() - 3))).chat.completions.create(
            model=model, temperature=0, max_tokens=max_tokens,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kwargs)
        telemetry.note_llm(model, getattr(out, "usage", None))
        text = out.choices[0].message.content
        return text.strip() if text else None
    except Exception as e:
        name, msg = type(e).__name__, str(e)
        print(f"llm {model} try {attempt + 1}: {name}: {msg[:140]}")
        if "RateLimit" in name and DAILY.search(msg):
            _dead[model] = time.time()  # daily cap reached: skip this model until it resets
            return None
        if "NotFound" in name or "Authentication" in name or "PermissionDenied" in name:
            _dead[model] = time.time()
            return None
        return "RETRY" if "RateLimit" in name and attempt < 2 else None


def chat_json(system, user, max_tokens=500, live=None):
    text = chat(system, user, max_tokens, json_mode=True, live=live)
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
