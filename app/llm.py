"""Model calls through the LLM_CHAIN fallback list (base_url|model|KEY_ENV_NAME), tried in order."""
import json
import os
import re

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
        try:
            client = _clients.setdefault(base_url, OpenAI(base_url=base_url, api_key=key, timeout=25, max_retries=0))
            kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
            out = client.chat.completions.create(
                model=model, temperature=0, max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kwargs)
            text = out.choices[0].message.content
            if text:
                return text.strip()
        except Exception as e:  # rate limit, timeout or a retired model id: try the next one
            print(f"llm {model}: {type(e).__name__}: {str(e)[:120]}")
    return None


def chat_json(system, user, max_tokens=500):
    text = chat(system, user, max_tokens, json_mode=True)
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
