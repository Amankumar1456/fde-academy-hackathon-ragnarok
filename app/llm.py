"""Model calls through the LLM_CHAIN fallback list (base_url|model|KEY_ENV_NAME), tried in order."""
import json
import os
import re
import time

from openai import OpenAI

from config import MODELS

_clients = {}


def available():
    return any(k == "NONE" or os.environ.get(k) for _, _, k in MODELS) and not os.environ.get("LLM_MOCK")


def chat(system, user, max_tokens=500, json_mode=False):
    """Return the first model's reply text, or None when no model answers."""
    if os.environ.get("LLM_MOCK"):
        return None
    for base_url, model, key_env in MODELS:
        key = os.environ.get(key_env, "") if key_env != "NONE" else "none"
        if not key:
            continue
        for attempt in range(3):  # free tiers rate-limit by the minute: wait and retry before moving down the chain
            text = _call(base_url, model, key, system, user, max_tokens, json_mode, attempt)
            if text != "RETRY":
                break
            time.sleep(4 * (attempt + 1))
        if text and text != "RETRY":
            return text
    return None


def _call(base_url, model, key, system, user, max_tokens, json_mode, attempt):
    """One request. Returns the text, "RETRY" on a rate limit worth waiting for, or None to move down the chain."""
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
    except Exception as e:  # rate limit, timeout or a retired model id
        print(f"llm {model} try {attempt + 1}: {type(e).__name__}: {str(e)[:100]}")
        return "RETRY" if "RateLimit" in type(e).__name__ and attempt < 2 else None


def chat_json(system, user, max_tokens=500):
    text = chat(system, user, max_tokens, json_mode=True)
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
