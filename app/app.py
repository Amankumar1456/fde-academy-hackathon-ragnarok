"""LaneSure claims desk assistant: POST /ask (contract in hackathon/API.md).

Pipeline: guards (refuse, check role and ownership) -> route by what the question asks -> database tools,
calculation engine or clause retrieval -> reply with value and clause-level sources -> mask the reply.

Run from the repository folder:  python app/app.py   (serves http://127.0.0.1:8000/ask, docs at /docs)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import router  # noqa: E402
from guards import mask_text  # noqa: E402

app = FastAPI(title="LaneSure claims desk assistant")


class User(BaseModel):
    id: str
    role: str


class Ask(BaseModel):
    question: str
    user: User
    conversation_id: str | None = None


@app.post("/ask")
def ask(req: Ask):
    user = {"id": req.user.id.strip(), "role": req.user.role.strip().lower()}
    try:
        out = router.handle(req.question, user, req.conversation_id)
    except Exception as e:  # never return a 500 to the desk; say what failed instead
        print(f"error: {type(e).__name__}: {e}")
        out = {"answer": "Sorry, I could not work that out. Please try again or ask the desk.", "value": None,
               "sources": [], "refused": False}
    out["answer"] = mask_text(out.get("answer", ""), user["role"])
    if isinstance(out.get("value"), str):
        out["value"] = mask_text(out["value"], user["role"])
    return out


@app.get("/health")
def health():
    """Which storage the service is using right now (hosted or local fallback). Shows no keys."""
    import store
    return {"ok": True, **store.describe()}


@app.get("/", response_class=HTMLResponse)
def home():
    page = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "index.html")
    if os.path.exists(page):
        return open(page, encoding="utf-8").read()
    return '<p>LaneSure claims desk assistant. Try it at <a href="/docs">/docs</a>.</p>'


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
