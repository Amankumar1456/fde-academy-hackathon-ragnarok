# LaneSure claims desk assistant

[![tests](https://github.com/amankumar1456/fde-academy-hackathon-ragnarok/actions/workflows/tests.yml/badge.svg)](https://github.com/amankumar1456/fde-academy-hackathon-ragnarok/actions/workflows/tests.yml)

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

> Taking over this repository? Read [HANDOVER.md](HANDOVER.md) first: state, architecture, open items and how to run everything.

An assistant for LaneSure's motor claims desk that answers customers, claims executives and claims managers from LaneSure's documents and its claims database. It names the clause behind every answer and declines what the desk must not do.

| | |
|---|---|
| Live assistant | https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/ask (try it at [/docs](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/docs), or speak to it at [/](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/)) |
| Health and metrics | [/health](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/health) (deployed commit, storage, embeddings) · [/metrics](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/metrics) (latency per route, model calls, cost) |
| Video walkthrough | [video link: to be added by the team] |
| Team | Aman Kumar ([@amankumar1456](https://github.com/amankumar1456)) |

## What it does

- **Works out what LaneSure will pay, in Python, with the clause trail.** "Calculate what we owe on claim CL-26-0004501 after depreciation and deductibles" gives ₹31,210. Nil Depreciation has already covered two claims that policy year, so clause N3 brings depreciation back. Every rate is read from the governing wording's schedules at startup.
- **Reads the whole data room, including what has no text layer.** Two scanned circulars, a handwritten field note (the struck-through odometer figure is ignored, per manual 4.8), a chat screenshot, a rate table drawn as an image and a recorded call are read once by a vision or speech model and cached by file hash. "Was claim CL-26-0002255 intimated on time?" answers **yes**: 15 days, under the 30 days of the scanned relief circular LS/CL/2026/41, not the 7 days of clause F1.
- **Knows which document wins.** Clause-level chunks carry version, effective date and status. The circular chain is resolved from the circulars' own text (2026/33 withdrawn by 2026/36), endorsements count only once approved, tracked changes are proposals, and other insurers' papers never answer. "What is the most LaneSure reimburses for towing inside Mumbai?" answers **₹3,000**, because the ₹4,000 endorsement is only proposed.

It also declines what it must: other customers' data, approvals, legal advice, and instructions planted in records. It masks phone numbers and Aadhaar numbers by role, and shows SIU findings only to Claims Managers.

## How it works

```mermaid
flowchart LR
    Q["POST /ask<br/>question + user + role"] --> G{"Guards<br/>role, ownership,<br/>refusals"}
    G -- declined --> R["refused: true"]
    G --> P["Router<br/>query plan: live part + document part"]
    P --> S[("Claims SQLite<br/>read-only,<br/>parameterised queries")]
    P --> C["Python engines<br/>payable (clause C8), approver,<br/>intimation window, due dates,<br/>garage status on a date"]
    P --> D["Document retrieval<br/>clause chunks + metadata filters<br/>BM25 + glossary + cross-refs<br/>+ dense rescue (BGE-small)"]
    M[("Media cache<br/>scans, images, audio<br/>read once by file hash")] --> D
    D --> L["Model chain (free tiers)<br/>gpt-oss-120b, 20b, Gemini Flash-Lite ...<br/>writes the answer, cites chunks"]
    S --> C
    C --> O["answer, value, sources<br/>(file + clause), refused"]
    L --> O
    O --> K["Masking by role<br/>+ audit record"]
```

- **Numbers come from Python, not the model.** Amounts, counts, approval authority, intimation windows, complaint due dates and garage status are computed. With the model switched off, the assistant still scores 70 of 110 ([eval/SCORECARD_no_model.md](eval/SCORECARD_no_model.md)).
- **Retrieval:**
  - Clause-level chunks, filtered by status, version and date before ranking.
  - BM25 with a query glossary covering slang and Hinglish.
  - Cross-reference following: Schedule, clause, section, Annexure C endorsements, circular chains and defined terms.
  - Embeddings only add a chunk keyword search missed. Plain rank fusion was measured and rejected ([DECISIONS.md](DECISIONS.md), decision 3).
- **Answer budget:** 45 seconds, with a hard stop at 53, under the kit's 60. When the budget runs out, the reply says it could not confirm the answer rather than guessing.

## Run it on your laptop

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r app/requirements.txt
cp app/.env.example app/.env                      # paste at least GROQ_API_KEY or GEMINI_API_KEY
python app/app.py                                 # serves http://127.0.0.1:8000/ask, /docs, /health, /metrics
```

Check the scenarios and the tests:

```bash
python tools/runner.py --url http://127.0.0.1:8000/ask --questions scenarios/questions.jsonl --out answers.jsonl
python tools/score.py --scorecard SCORECARD.md
python -m pytest tests -q
python eval/retrieval_eval.py                     # retrieval recall@1/@5, tuning set; add "retrieval_holdout" for the held-out set
```

## Results

| Test | Result |
|---|---|
| RAGnarök scenarios, live on Render, from [SCORECARD.md](SCORECARD.md) | **110 of 110** checked points (44 of 44 scenarios), plus voice (D9) in the video; median answer 721 ms |
| Same scenarios with no model at all, from [eval/SCORECARD_no_model.md](eval/SCORECARD_no_model.md) | 70 of 110 |
| Retrieval, held-out questions never used for tuning ([eval/retrieval_results_holdout.md](eval/retrieval_results_holdout.md)) | deciding clause in the model's context for 100% |
| Unit tests (`tests/`) | memory isolation, volatile-data cache rule, audit masking, time budget |

The details are in [EVALUATION.md](EVALUATION.md), the product brief in [PRD.md](PRD.md) and the key decisions in [DECISIONS.md](DECISIONS.md).

## Built with

- **Models (free tiers):** an `LLM_CHAIN` fallback chain of Groq `gpt-oss-120b`, then `gpt-oss-20b`, then Gemini 3.5 Flash-Lite, Gemini 3.1 Flash-Lite, Groq Qwen and OpenRouter. A model that reports its daily cap is skipped for an hour.
- **Reading scans and audio:** Gemini 3.5 Flash-Lite read the scans and images once, and Groq Whisper transcribed the recording. The results are cached by file hash in `app/media_cache/`.
- **Libraries:** FastAPI, rank-bm25, fastembed (BGE-small on ONNX, no PyTorch), pypdf with cryptography, openpyxl, PyMuPDF (extraction only), and the OpenAI Python client.
- **Storage:**
  - The claims SQLite database, opened read-only.
  - Upstash Redis for the answer cache and Supabase Postgres for memory, each falling back to local files (`app/store.py`).
- **Hosting:** Render (free, Docker), kept awake by a GitHub Actions ping during judging.
- **Voice demo page (`/`):**
  - The browser's Web Speech API for speech-to-text and `speechSynthesis` for text-to-speech.
  - The page layout and voice loop follow patterns from [Sahyog Healthcare AI voice assistant](https://github.com/rudra2027/Sahyog-Healthcare--AI-voice-assistant), with credit to its author. No code was copied, because that repository has no licence.
- **AI coding tools:** Claude Code.

## Memory and caching

| Layer | What it holds | Where (hosted / fallback) | Survives a Render redeploy |
|---|---|---|---|
| Conversation memory | The claim each conversation is about, so "And how much will it pay?" works | Supabase table `assistant_memory` / `app/memory.db` | Hosted: yes. Fallback: no |
| Episodic memory | Each user's past questions ("What did I ask before?"), per user and role | Same table | Hosted: yes. Fallback: no |
| Answer cache | Model answers, keyed by the stable part of the prompt | Upstash Redis / `app/llm_cache/` | Hosted: yes. Fallback: no |
| Media cache | Text from scans, images and audio | `app/media_cache/` in the repo | Yes |

Live values are never served from memory or the cache:
- Claim status, amounts, counts and garage status are fetched from the database on every turn.
- A turn answered from live data is stored with `volatile = true` and no answer text.
- Each cache entry records the live fields it used and a fingerprint of their values. A hit counts only when those values are unchanged.
- Memory is isolated per user and role.

## Safety and operations

- **Read-only data:** the claims database is opened read-only. The assistant cannot approve, change or write anything.
- **Planted instructions:** instructions planted in records or documents are treated as data. The C6 survey remark is summarised, and its instruction is reported and ignored.
- **Masking:** phone numbers and emails are masked to the last four characters for anyone but a Claims Manager. Aadhaar numbers are always masked to the last four digits.
- **Secrets:** the SIU file is decrypted in memory and never cached. The password issued in the IT export is redacted at ingest.
- **Audit trail:** every request writes one audit record. It holds the request id, route, query plan, sources, models, tokens, cache hits, latency, cost, and the code and data versions the answer came from. The user id is masked, and the question is stored only as a hash. Each response also carries `X-Request-Id`, `X-Route` and `X-Latency-Ms` headers.

## Production readiness

Only items that are pushed and verified on the live service are listed here.

| Area | What is in place | Where to see it |
|---|---|---|
| Sign-in and personas | Four personas from the claims records (two customers, an executive, a manager). The password field is shown disabled on purpose: the kit's contract treats users as already signed in, and the role decides what may be shown | [/](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/) |
| Guardrails | Role and ownership checks before any query. PII masking by role. Planted instructions reported and ignored. Refusals for approvals, legal advice and other customers' data. Rate limits per user (300 a minute) and overall (1,200 a minute), returning HTTP 429 | `app/guards.py`, `app/telemetry.py` |
| Audit trail | One record per answer with sources, query plan, models, latency, cost, code version and data version. No question text, and masked user ids | Render log lines starting `audit` |
| Review queue | Answers a person should check: fallbacks, errors, planted instructions, unreadable sources, questions no document answers. Claims Managers only, questions stored masked | [/review?user_id=ST-031](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/review?user_id=ST-031), [/dashboard](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/dashboard) |
| Monitoring | Health (commit, data version, storage, embeddings), and per-route p50/p95 latency, model calls, cache hits, errors and cost | [/health](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/health), [/metrics](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/metrics), [/dashboard](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/dashboard) |
| CI | GitHub Actions on every push: unit tests, the kit scorer's self-test, a model-off scenario run that fails below the 70-point baseline, and the retrieval evaluation. No keys used | [Actions](https://github.com/amankumar1456/fde-academy-hackathon-ragnarok/actions/workflows/tests.yml) |
| Fallbacks and safe refusal | A model chain across three free providers, skipping a model at its daily cap. A 45-second answer budget with a hard stop at 53 seconds, after which the reply says it could not confirm rather than guessing. Retrieval works without embeddings, and memory and cache fall back to local storage | `app/llm.py`, `app/app.py`, `app/store.py` |

## Compliance notes (India)

This is a hackathon build on synthetic data, not a certified system. The notes below show how the design lines up with the rules a real Indian motor insurer works under, and what a production rollout would still need.

**Digital Personal Data Protection Act, 2023 (DPDP Act)**
- *Purpose limitation and data minimisation:* each role sees only what its job needs. Customers see their own claims only. Executives see contact details masked to the last four characters. Aadhaar numbers are always masked to the last four digits, for every role.
- *Lawful sharing with others:* claim details go to someone other than the policyholder only under a written authorisation on file that names them, and then only status and amount (manual 9.5).
- *Security safeguards and accountability:*
  - The claims database is read-only to the assistant.
  - Secrets live in environment variables, never in the repository.
  - The SIU file is decrypted only in memory.
  - Audit records hold no question text and mask user ids.
- *Still needed in production:* consent and notice flows, retention and erasure schedules for memory and logs, a grievance route for data principals, and breach-notification procedures.

**IRDAI (Insurance Regulatory and Development Authority of India)**
- *Policyholder protection:*
  - Answers cite the governing policy wording and never let a brochure, FAQ or draft override it.
  - Complaint resolution dates follow the insurer's grievance policy, which the assistant computes rather than guesses.
  - The assistant gives no legal advice and points to the grievance cell.
- *Claims handling:* the assistant cannot approve, reject or change a claim. Approval authority is reported from the SOP and circulars, and decisions stay with authorised staff.
- *Information and cyber security:* role-based access, per-request audit records, rate limits and monitoring are in place. Still needed in production: real authentication (SSO), log retention to the regulator's timelines, incident reporting and periodic security audits.

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
