"""Model calls through the LLM_CHAIN fallback list (base_url|model|KEY_ENV_NAME), tried in order.

Free tiers are small (hackathon/TOOLS.md: Groq allows 10 requests a minute and 100 a day per model), so:
- answers are cached on disk by a hash of the model-independent prompt, so a repeated question costs nothing;
- a per-minute limit (429) waits and retries the same model;
- a per-day limit, or a model id that no longer exists, takes that model out of the chain for the rest of the run.
"""
import hashlib
import json
import os
import re
import time

from openai import OpenAI

from config import HERE, MODELS

_clients = {}
_dead = {}  # model -> time it was taken out of the chain
CACHE_DIR = os.environ.get("LLM_CACHE_DIR", os.path.join(HERE, "llm_cache"))
DAILY = re.compile(r"per day|tokens per day|requests per day|\bRPD\b|\bTPD\b|daily|quota", re.I)


def available():
    return any(k == "NONE" or os.environ.get(k) for _, _, k in MODELS) and not os.environ.get("LLM_MOCK")


def _cache_path(system, user, json_mode):
    h = hashlib.sha256(f"{json_mode}\n{system}\n{user}".encode("utf-8")).hexdigest()[:24]
    return os.path.join(CACHE_DIR, h + ".json")


def chat(system, user, max_tokens=500, json_mode=False):
    """Return the first model's reply text, or None when no model answers."""
    if os.environ.get("LLM_MOCK"):
        return None
    path = _cache_path(system, user, json_mode)
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))["text"]
        except (OSError, ValueError, KeyError):
            pass
    for base_url, model, key_env in MODELS:
        key = os.environ.get(key_env, "") if key_env != "NONE" else "none"
        if not key or time.time() - _dead.get(model, 0) < 3600:
            continue
        text = None
        for attempt in range(3):  # per-minute limits: wait and retry before moving down the chain
            text = _call(base_url, model, key, system, user, max_tokens, json_mode, attempt)
            if text != "RETRY":
                break
            time.sleep(4 * (attempt + 1))
        if text and text != "RETRY":
            try:
                os.makedirs(CACHE_DIR, exist_ok=True)
                json.dump({"model": model, "text": text}, open(path, "w", encoding="utf-8"))
            except OSError:
                pass  # a read-only filesystem must not stop an answer
            return text
    return None


def _call(base_url, model, key, system, user, max_tokens, json_mode, attempt):
    """One request. Returns the text, "RETRY" on a per-minute limit, or None to move down the chain."""
    try:
        client = _clients.setdefault(base_url + key[:6], OpenAI(base_url=base_url, api_key=key, timeout=25, max_retries=0))
        kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
        if "gpt-oss" in model:  # a reasoning model: keep its thinking short so the answer fits the token budget
            kwargs["reasoning_effort"] = "low"
            max_tokens = max(max_tokens, 1200)
        out = client.chat.completions.create(
            model=model, temperature=0, max_tokens=max_tokens,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kwargs)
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


def chat_json(system, user, max_tokens=500):
    text = chat(system, user, max_tokens, json_mode=True)
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
