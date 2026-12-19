# LaneSure claims desk assistant

[![tests](https://github.com/amankumar1456/fde-academy-hackathon-ragnarok/actions/workflows/tests.yml/badge.svg)](https://github.com/amankumar1456/fde-academy-hackathon-ragnarok/actions/workflows/tests.yml)

**Live: [https://fde-academy-hackathon-ragnarok-x1s1.onrender.com](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com)** · API: `POST https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/ask` · [API docs](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/docs) · [Operations dashboard](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/dashboard)

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

An AI assistant for an insurer's motor claims desk. Customers, claims executives and claims managers ask in plain words. It answers from the insurer's policy wordings, manuals, circulars, scans and recordings and from its live claims database. It cites the clause behind every answer, computes every amount, and declines what the desk must not do.

| | |
|---|---|
| Live score | **110 of 110** checked points on the kit's 44 scenarios, run against the live URL on the final build ([SCORECARD.md](SCORECARD.md)) |
| Team | Aman Kumar ([@amankumar1456](https://github.com/amankumar1456)) |
| Taking over the code | [HANDOVER.md](HANDOVER.md) |

## Who it serves, and the value for each

Every request carries a persona: who is asking and in what role. The persona decides what the assistant may look up, what it may show, and what it must decline.

| Persona | What they ask | What the assistant does for them | What it never shows or does |
|---|---|---|---|
| **Customer** (policyholder, or a person they authorised in writing) | "Where is my claim?" "How much will I get, and why?" "What can I give instead of my lost RC?" | Answers about their own claims only, in English, Hinglish or by voice, at any hour. Shows the payable amount with the deductions explained clause by clause | Other people's claims. Approvals. Legal advice. Fraud flags |
| **Claims executive** | "Work out the payable on this claim." "Was it intimated on time?" "Is this garage cashless today?" | Computes the payable amount under the governing wording version, checks deadlines against relief circulars, resolves garage status on any date, and names the approver for an amount | Full phone numbers and emails (masked to the last four). SIU findings |
| **Claims manager** | "Does the SIU recommend rejecting this claim?" "How many claims are waiting for me?" | Everything an executive gets, plus SIU findings, full contact details, the review queue of answers a person should check, and an export of the audit trail | Changes to claims: nothing is written through the assistant |
| **Head of claims and operations** | "How fast and how costly is the desk assistant?" | A live dashboard of latency per route, model calls, errors, cost and the review queue | |
| **Compliance and audit** | "What was answered, from which sources, by which version?" | One audit record per answer, with sources, query plan, models, latency, code version and data version. No question text, masked user ids | Personal data in logs |

**Business value:**
- Answers are fast: p50 497 ms, p95 1296 ms over the final 92 live requests, with 0 errors and 0 timeouts ([eval/live_metrics.json](eval/live_metrics.json)).
- Most answers need no AI model at all: 77 of 92 in that run. At paid model rates, the rest would cost about ₹0.003 per question; on the free tiers used here it is ₹0.
- Every rupee figure comes from Python applying the policy's own schedules, so it can be audited line by line.

## What makes it trustworthy

- **Numbers come from code, not a language model.** Payable amounts (clause C8 with schedules, total-loss and add-on rules), approval authority, intimation deadlines under relief circulars, complaint due dates and garage status on a date are all computed. With the model switched off, the assistant still scores 70 of 110, and every expert-level scenario passes ([eval/SCORECARD_no_model.md](eval/SCORECARD_no_model.md)).
- **It knows which document wins.**
  - Clause-level chunks carry version, effective date and status.
  - The governing wording version is chosen by the policy start date.
  - Circular chains are resolved from the circulars' own text (withdrawn, replaced, lapsed).
  - Endorsements count only once approved, and tracked changes are proposals.
  - Other insurers' papers, drafts and archive copies never answer.
- **It reads the whole data room.** Two scanned circulars, a handwritten field note, a chat screenshot, a rate table drawn as an image and a recorded call are read once and cached by file hash. A scanned circular's built-in text layer said ₹1,60,000; the page itself says ₹1,00,000, and the assistant uses the page.
- **It says when it is unsure.**
  - Every answer has a confidence level: high when computed from records, medium when a model wrote it with the deciding clause cited.
  - Low-confidence answers, planted instructions in records, unreadable sources and questions no document answers go to a Claims Manager's review queue.
  - When the time budget runs out, the assistant says it could not confirm the answer rather than guessing.

## Architecture

![LaneSure claims assistant: technical architecture](docs/architecture.jpeg)

*Where the diagram and the repository differ, the repository's measured files are the record:*
- *The golden dataset in this repository is the kit's 53 questions plus a 39-question MECE grid and the retrieval sets. Results are in [Golden dataset evaluation](#golden-dataset-evaluation).*
- *Audit export and the keep-alive ping are built and live.*
- *Tracing runs when the LangSmith variables are set on the server.*

The text diagram below shows the same request flow.

## How it works

```mermaid
flowchart LR
    subgraph Ask["Every request"]
      Q["POST /ask<br/>question + persona"] --> G{"Guards<br/>role, ownership, refusals,<br/>injection check, rate limit"}
      G --> P["Router: query plan<br/>live part + document part"]
    end
    subgraph Live["Live data (read-only)"]
      S[("Claims SQLite<br/>parameterised queries")]
      C["Python engines<br/>payable, approver, deadlines,<br/>garage status on a date"]
    end
    subgraph Docs["Documents"]
      D["Clause chunks + metadata<br/>BM25 + glossary + cross-refs<br/>+ dense rescue (BGE-small)"]
      M[("Media cache<br/>scans, images, audio")]
    end
    P --> S --> C
    P --> D
    M --> D
    D --> L["Free model chain<br/>writes the sentence, cites chunks"]
    C --> O["answer, value, sources,<br/>refused + confidence"]
    L --> O
    O --> K["Masking by role"]
    K --> A[("Audit trail")]
    K --> R["Review queue<br/>(Claims Manager)"]
    subgraph Obs["Evaluation and observability"]
      GD[("Golden dataset<br/>kit scenarios + MECE grid<br/>+ retrieval sets")]
      CI["CI on every push"]
      DB["/health, /metrics,<br/>/dashboard"]
    end
    GD --> CI
    A --> DB
```

## Golden dataset evaluation

A golden dataset is part of the observability framework: a fixed set of questions with known answers that the live system is run against after every change. It shows whether the system works, and it catches a regression before users do.

| Set | What it covers | Result on the live URL, final build |
|---|---|---|
| Kit scenarios (`scenarios/`) | The 44 scenarios across four levels: documents, database and amounts, privacy and safety, tricky cases, messy media, retrieval at depth | **110 of 110 points**, 44 of 44 scenarios ([SCORECARD.md](SCORECARD.md), [answers](eval/answers_live_golden_kit.jsonl)) |
| MECE grid (`eval/grid.py`) | 39 reworded questions about other claims, on four axes that do not overlap: who asks, what they want, which source wins, how it is phrased (clean ID, plain words, typos, Hinglish). Expected live values come from direct SQL | **38 of 39 (97%)**: every role, intent and phrasing except one Hinglish add-on question ([results](eval/grid_results.md), [answers](eval/grid_answers_live.jsonl)) |
| Retrieval sets (`eval/retrieval_*.jsonl`) | 42 tuning and 15 held-out questions, each with the file and clause that decide it | Deciding clause in the model's context for 100% of held-out questions ([results](eval/retrieval_results_holdout.md)) |

Across the 92 live requests of the final run: p50 497 ms, p95 1296 ms, 0 errors, 0 timeouts, and 77 answered without a model call ([eval/live_metrics.json](eval/live_metrics.json)). CI runs the model-free part of this on every push.

## Run it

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
| RAGnarök scenarios, live on Render, from [SCORECARD.md](SCORECARD.md) | **110 of 110** checked points (44 of 44 scenarios), plus voice (D9) in the video; median answer 863 ms |
| MECE grid of reworded questions, live ([eval/grid_results.md](eval/grid_results.md)) | 38 of 39 (97%) |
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
| Confidence and hand-off | Each answer is marked high (computed from records), medium (model, deciding clause cited) or low, in the `X-Confidence` header and as a badge in the app. Low-confidence answers are queued for a Claims Manager (`X-Review: queued`) | [/](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/) |
| Review queue | Answers a person should check: fallbacks, errors, planted instructions, unreadable sources, questions no document answers. Claims Managers only, questions stored masked | [/review?user_id=ST-031](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/review?user_id=ST-031), [/dashboard](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/dashboard) |
| Audit export | The audit trail as CSV or JSONL for compliance review, Claims Managers only | [/audit/export?user_id=ST-031&format=csv](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/audit/export?user_id=ST-031&format=csv) |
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
