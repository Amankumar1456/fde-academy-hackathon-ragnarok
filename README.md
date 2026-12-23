<p align="center"><img src="docs/assets/banner.png" alt="LaneSure Claims Desk Assistant: code computes every rupee, the model only writes the sentence" width="100%"></p>

<h1 align="center">LaneSure Claims Desk Assistant</h1>
<p align="center"><b>A claims assistant for a motor insurer's customers, executives and managers. It combines read-only SQL, clause-level retrieval and a Python rules engine, and cites the clause behind its answers.</b></p>

<p align="center">
  <a href="https://github.com/amankumar1456/fde-academy-hackathon-ragnarok/actions/workflows/tests.yml"><img src="https://github.com/amankumar1456/fde-academy-hackathon-ragnarok/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/retrieval-BM25%20%2B%20rules%20%2B%20BGE%20rescue-A78BFA" alt="Retrieval: BM25, metadata rules, BGE rescue">
  <img src="https://img.shields.io/badge/FastAPI-UI%20%2B%20API-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <a href="SCORECARD.md"><img src="https://img.shields.io/badge/live%20score-110%20%2F%20110-2EA043" alt="Live score: 110 of 110"></a>
</p>

<p align="center"><a href="https://fde-academy-hackathon-ragnarok-x1s1.onrender.com"><b>Live app</b></a> · <a href="#architecture">Architecture</a> · <a href="#demo">Demo</a> · <a href="#results">Results</a> · <a href="#design-decisions">Design decisions</a> · <a href="#failure-modes--limitations">Limitations</a> · <a href="#quickstart">Quickstart</a></p>

<p align="center"><sub>Built at FDE Academy Hackathon RAGnarök · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap</sub></p>

## TL;DR

- **Problem:** a claims answer depends on which policy wording, circular or correction was in force on a date, on live claim data, and on who is asking. One wrong document gives a wrong amount.
- **What I built:** an assistant that routes each question to read-only SQL, a Python payable engine or clause retrieval. The language model writes the sentence for document questions; it never does the maths.
- **Proof:** **110 of 110 points** on the event's 44 scored scenarios, run against the live service ([SCORECARD.md](SCORECARD.md)). On 39 reworded questions of my own it got 38 right ([results](eval/grid_results.md)).
- **Speed and cost:** p50 497 ms and p95 1,296 ms over 92 live requests, 77 of them answered without a model call, at ₹0 on free tiers ([metrics](eval/live_metrics.json)).
- **Stack:** Python · FastAPI · SQLite · BM25 · BGE-small · Groq and Gemini · Upstash Redis · Supabase · Render

## Architecture

**Each request passes four stages: check who is asking, understand the question, find and compute, then write and check.** The entity map in the middle shows how claims, policies, clauses and circulars link together, so the code can work out which document wins.

<p align="center"><a href="docs/assets/architecture.png"><img src="docs/assets/architecture.png" alt="Technical architecture: gate, understand, find and compute, write and check; state and data stores; entity map; production lanes" width="100%"></a></p>
<p align="center"><sub>Click the diagram for full size.</sub></p>

**What to look for**

| Part of the diagram | Why it matters |
|---|---|
| **1 Gate** | Role and ownership are checked before any query runs. A role typed into the question is ignored |
| **2 Understand** | One question can need live facts, document rules and a calculation. The router splits it into a plan |
| **3 Find and compute** | SQL is parameterised and read-only. Amounts come from Python applying the policy's own schedules |
| **4 Write, check, hand off** | The model phrases the answer from the retrieved clauses. Low-confidence answers go to a person |
| **Entity map** | The wording version is picked by policy start date, and circular chains resolve to the one in force |

**Boundary:** permissions, SQL, amounts, dates and approval limits are deterministic code. The model does one narrow job, writing answers to document questions, and has a 45-second budget before the assistant says it could not confirm.

<details>
<summary><b>Where the diagram and the code differ</b></summary>

The diagram is a snapshot from the event. The code and the measured files in this repository are the record:

- **Now built, shown as planned:** the audit export, the keep-alive ping, and request tracing (which runs only where the LangSmith variables are set).
- **Test set:** the diagram mentions an 84-question grid and a refuse-all score. Those came from a separate planning grid that is not in this repository. The grid here has 39 questions.
- **CI:** each push runs the unit tests, the kit scenarios with the model off, and the retrieval evaluation. It does not run the full live set.
- **Model order:** Groq, then Gemini, then Groq Qwen and OpenRouter.

</details>

<details>
<summary><b>The same request flow as a text diagram</b></summary>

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

</details>

## Demo

**Try it: [fde-academy-hackathon-ragnarok-x1s1.onrender.com](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com)** (free hosting, so the first load can be slow). Pick a persona, then ask. There is also an [API reference](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/docs) and an [operations dashboard](https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/dashboard).

<p align="center"><img src="docs/assets/demo-chat.png" alt="The live app: a payable amount computed clause by clause with its sources, then an approval request declined" width="100%"></p>
<p align="center"><sub>The live app, signed in as a claims executive: an amount worked out clause by clause, then an approval request declined.</sub></p>

## Who it serves

The persona on each request decides what the assistant may look up, what it may show and what it must decline.

| Persona | What they ask | What the assistant does for them | What it never shows or does |
|---|---|---|---|
| **Customer** (policyholder, or a person they authorised in writing) | "Where is my claim?" "How much will I get, and why?" "What can I give instead of my lost RC?" | Answers about their own claims only, in English, Hinglish or by voice, at any hour. Shows the payable amount with the deductions explained clause by clause | Other people's claims. Approvals. Legal advice. Fraud flags |
| **Claims executive** | "Work out the payable on this claim." "Was it intimated on time?" "Is this garage cashless today?" | Computes the payable amount under the governing wording version, checks deadlines against relief circulars, resolves garage status on any date, and names the approver for an amount | Full phone numbers and emails (masked to the last four). SIU findings |
| **Claims manager** | "Does the SIU recommend rejecting this claim?" "How many claims are waiting for me?" | Everything an executive gets, plus SIU findings, full contact details, the review queue of answers a person should check, and an export of the audit trail | Changes to claims: nothing is written through the assistant |
| **Head of claims and operations** | "How fast and how costly is the desk assistant?" | A live dashboard of latency per route, model calls, errors, cost and the review queue | |
| **Compliance and audit** | "What was answered, from which sources, by which version?" | One audit record per answer, with sources, query plan, models, latency, code version and data version. No question text, masked user ids | Personal data in logs |

## What it does

- **Computes the payable amount** line by line: depreciation, deductibles, total loss, consumables and add-on limits, each with its clause.
- **Picks the document that governs.** It chooses the wording by policy start date, follows circulars that were withdrawn, replaced or lapsed, and never answers from drafts, archives or another insurer's papers.
- **Reads the messy files:** scanned circulars, a handwritten note, a chat screenshot, a rate table saved as an image and a recorded call. One scan's hidden text layer said ₹1,60,000 while the page says ₹1,00,000; the assistant uses the page.
- **Understands how people ask:** plain words, typos, loosely written claim IDs, Hinglish and voice.
- **Declines what it must:** approvals, legal advice and other people's claims. Instructions planted in records are reported, never followed.
- **Says when it is unsure,** and queues low-confidence answers for a claims manager.

## Design decisions

| Decision | Alternatives considered | Why this one | Trade-off accepted |
|---|---|---|---|
| **Python computes amounts, counts, dates and permissions** | Let the model answer from retrieved text; let the model write SQL | With the model switched off it still scores 70 of 110, including every payable amount | Each new kind of calculation needs code |
| **Chunk by clause, tagged with version, date and status** | Page or fixed-size chunks | Metadata rules took wrong-document checks from 0 of 3 to 3 of 3 passing | A chunker for each document family |
| **Embeddings rescue what BM25 misses** | BM25 only; reciprocal rank fusion | Fusion cut the tuning set from 100% to 92% in context; the rescue kept it at 100% and lifted held-out questions from 93% to 100% | More memory, and recall@1 did not improve |
| **Read scans and audio once, cached by file hash** | OCR at startup; vision on every request | Scans, images and audio went from 25%, 33% and 0% in context to 100% each | A changed file must be extracted again |
| **gpt-oss-120b first, then a fallback chain** | gpt-oss-20b first | The smaller model failed three scenarios in local runs | Slower when a model is called; daily free-tier caps |

The full reasoning is in [DECISIONS.md](DECISIONS.md), and the retrieval experiments are in [eval/RETRIEVAL_HISTORY.md](eval/RETRIEVAL_HISTORY.md).

## Results

**At submission:** live service, build `ab8c7e3`, 19 December 2026.

| Test | Result | Source |
|---|---|---|
| Event scenarios | **110 of 110** points, 44 of 44 scenarios | [SCORECARD.md](SCORECARD.md) |
| Reworded questions about other claims, across role, intent, source and phrasing | **38 of 39 (97%)** | [eval/grid_results.md](eval/grid_results.md) |
| Latency over 92 requests | p50 497 ms, p95 1,296 ms, 0 errors, 0 timeouts | [eval/live_metrics.json](eval/live_metrics.json) |
| Answered without a model call | 77 of 92 | [eval/live_metrics.json](eval/live_metrics.json) |
| Cost per question | ₹0 on free tiers, about ₹0.003 at paid rates | [eval/live_metrics.json](eval/live_metrics.json) |

**Other measurements**

| Test | Result | Source |
|---|---|---|
| Event scenarios with no model at all | 70 of 110 | [eval/SCORECARD_no_model.md](eval/SCORECARD_no_model.md) |
| Deciding clause reaches the model, 15 held-out questions | 100% in context, 40% ranked first | [eval/retrieval_results_holdout.md](eval/retrieval_results_holdout.md) |
| First run of the reworded questions, before any fixes | 32 of 39 (82%) | [EVALUATION.md](EVALUATION.md) |

The reworded questions were then used to find fixes, so 82% is the fairer estimate for questions the system has never seen.

**Added after the 09:00 IST deadline on 19 December, and not included in the scores above:**
- **Exception linking:** circulars and manual rules are linked to the clauses they change when the documents are loaded, even when they don't name the clause.
- **Hands-free voice mode:** an experimental toggle, off by default.

## Failure modes & limitations

- **One question type is unstable.** On the Engine Protect cap, the model sometimes reads an approval limit as a policy cap. It passed on the live runs and fails in some local ones.
- **One Hinglish add-on question is answered wrongly** on the live grid.
- **The right clause is often not ranked first** (40% on held-out questions), so answers rely on the model reading the whole context. A reranker is the next thing to measure.
- **There is no real sign-in.** The event's API treats users as already signed in, so the user id and role in a request are trusted.
- **Free-tier limits apply.** When the main models reach their daily cap, smaller ones answer.
- **The review queue is not stored in a database,** so a redeploy can clear it.
- **Hands-free voice has not been tested with a real microphone.**

## Quickstart

```bash
git clone https://github.com/amankumar1456/fde-academy-hackathon-ragnarok.git && cd fde-academy-hackathon-ragnarok
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r app/requirements.txt
cp app/.env.example app/.env                        # add at least GROQ_API_KEY or GEMINI_API_KEY
python app/app.py                                   # http://127.0.0.1:8000
```

Set `LLM_MOCK=1` to run it with no model and no key.

**Check it:**

```bash
python -m pytest tests -q                           # unit tests, offline
python eval/retrieval_eval.py                       # retrieval; add retrieval_holdout for the held-out set
python tools/runner.py --url http://127.0.0.1:8000/ask --questions scenarios/questions.jsonl --out answers.jsonl
python tools/score.py --answers answers.jsonl       # event scenarios
```

## Project structure

```
app/
  app.py          FastAPI service: /ask, /health, /metrics, /dashboard, /review, /audit/export
  router.py       Picks the route and builds the query plan
  guards.py       Roles, ownership, refusals, masking, planted instructions
  calc.py         Payable engine and approval limits
  rules.py        Intimation and complaint deadlines
  garages.py      Garage cashless status on any date
  docs.py         Ingestion, clause chunks, circular chains, retrieval
  llm.py          Model fallback chain and answer cache
  telemetry.py    Audit records, confidence, review queue, metrics
eval/             Question sets, answers and results behind every number above
tests/            Offline unit tests
docs/             Diagram, banner and build plan
```

## Operations

What is running on the live service:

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

<details>
<summary><b>Memory and caching</b></summary>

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

</details>

<details>
<summary><b>Compliance notes (India): DPDP Act and IRDAI</b></summary>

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

</details>

## More documents

[PRD](PRD.md) · [Decisions](DECISIONS.md) · [Evaluation](EVALUATION.md) · [Scorecard](SCORECARD.md) · [Handover for developers](HANDOVER.md)

## Built with AI assistance

Built with Claude Code as the AI coding tool. The answers use free model tiers from Groq, Google Gemini and OpenRouter. Scans and images were read with Gemini, and the recording was transcribed with Groq Whisper.

## Context & credits

- **Built by** Aman Kumar ([@amankumar1456](https://github.com/amankumar1456)) for the RAGnarök hackathon. The starter kit, documents, claims database and scenarios came from the organisers.
- **Libraries:** FastAPI, rank-bm25, fastembed, pypdf, openpyxl, PyMuPDF and the OpenAI Python client.
- **Voice page:** the layout and voice loop follow patterns from [Sahyog Healthcare AI voice assistant](https://github.com/rudra2027/Sahyog-Healthcare--AI-voice-assistant). No code was copied, because that repository has no licence.

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
