# [Your project name]

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

> Before you build, read [hackathon/START_HERE.md](hackathon/START_HERE.md). Then replace every line in square brackets with your own words.

[One sentence: what your assistant does, and for whom.]

| | |
|---|---|
| Live assistant | [https://YOUR-URL/ask, and https://YOUR-URL/docs to try it] |
| Video walkthrough | [link, 8 to 10 minutes, see hackathon/VIDEO.md] |
| Team | [name and GitHub handle for each person] |

## What it does

- [The three things you are proudest of, each with one question it answers well]

## How it works

```mermaid
flowchart LR
    A["Your assistant<br/>POST /ask"]
    C([Customer]) --> A
    E([Claims executive]) --> A
    M([Claims manager]) --> A
    A --> D[("LaneSure documents")]
    A --> B[("Claims database<br/>read-only")]
    A --> L["Free AI model"]
```

[Redraw this diagram to show your own design: how you search the documents, query the database, check who may see what, and work out amounts.]


## Run it on your laptop

```bash
pip install -r app/requirements.txt
cp app/.env.example app/.env        # then paste your keys into app/.env
python app/app.py                   # serves http://localhost:8000/ask
```

[Change these lines if your start command is different. The judges run exactly what is written here.]

## Results

| Test | Result |
|---|---|
| RAGnarök scenarios, from [SCORECARD.md](SCORECARD.md) | [points] of 110 checked, plus voice |
| Your own tests in `eval/` | [result] |

The details are in [EVALUATION.md](EVALUATION.md), the product brief in [PRD.md](PRD.md) and the key decisions in [DECISIONS.md](DECISIONS.md).

## Built with

- **Models (free tiers):** Groq `gpt-oss-20b` and `gpt-oss-120b`, then Gemini 3.6 Flash and 3.5 Flash-Lite, then OpenRouter, as a fallback chain in `LLM_CHAIN`. Gemini 3.5 Flash-Lite reads the scans and images once; Groq Whisper transcribes the recording. Results are cached by file hash in `app/media_cache/`.
- **Libraries:** FastAPI, rank-bm25, pypdf with cryptography, openpyxl, PyMuPDF (extraction only), the OpenAI Python client.
- **Storage:** the claims SQLite database, opened read-only. Optional Upstash Redis for the answer cache and Supabase Postgres for memory, each falling back to local files (see `app/store.py`).
- **Hosting:** Render (free, Docker).
- **Voice demo page (`/`):** the browser's Web Speech API for speech-to-text and `speechSynthesis` for text-to-speech. The page layout and voice loop follow patterns from [Sahyog Healthcare AI voice assistant](https://github.com/rudra2027/Sahyog-Healthcare--AI-voice-assistant) (credit to its author). No code was copied: that repository has no licence.
- **AI coding tools:** Claude Code.

## Memory and caching

| Layer | What it holds | Where (hosted / fallback) | Survives a Render redeploy |
|---|---|---|---|
| Conversation memory | The claim each conversation is about, so "And how much will it pay?" works | Supabase table `assistant_memory` / `app/memory.db` | Hosted: yes. Fallback: no |
| Episodic memory | Each user's past questions ("What did I ask before?"), per user and role | Same table | Hosted: yes. Fallback: no |
| Answer cache | Model answers, keyed by the stable part of the prompt | Upstash Redis / `app/llm_cache/` | Hosted: yes. Fallback: no |
| Media cache | Text from scans, images and audio | `app/media_cache/` in the repo | Yes |

Live values are never served from memory or cache. Claim status, amounts, counts and garage status are fetched from the database on every turn. A turn answered from live data is stored with `volatile = true` and no answer text. Each cache entry records the live fields it used and a fingerprint of their values, and a hit counts only when those values are unchanged. Memory is isolated per user and role. Tests: `python -m pytest tests -q`.

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
