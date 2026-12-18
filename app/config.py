"""Settings shared by every module. app/.env is read once here; a variable already set in the environment wins."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
_ENV = os.path.join(HERE, ".env")
if os.path.exists(_ENV):
    for _line in open(_ENV, encoding="utf-8-sig"):
        _key, _eq, _val = _line.strip().partition("=")
        if _eq and not _key.startswith("#") and _val.strip():
            os.environ.setdefault(_key.strip(), _val.strip())

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(HERE, "..", "data"))
DOCS_DIR = os.path.join(DATA_DIR, "documents")
TODAY = os.environ.get("TODAY", "2026-12-18")  # the scenario date in hackathon/DATA.md
MODELS = [m.split("|") for m in os.environ.get("LLM_CHAIN", "").split(",") if m.count("|") == 2]
