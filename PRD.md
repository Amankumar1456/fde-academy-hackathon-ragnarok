# Product requirements (PRD): LaneSure claims desk assistant

LaneSure General Insurance is fictional and all data is synthetic. Live service: https://fde-academy-hackathon-ragnarok-x1s1.onrender.com (`POST /ask`, contract in `hackathon/API.md`).

## 1. Problem

A motor claims desk answers questions that depend on two things at once: 104 policy documents (wordings in several versions, manuals, circulars, bulletins, scans, a recording) and a live claims database of 1,150 claims (`data/database/lanesure_claims.db`). The right answer depends on which wording version, circular or correction governs on a given date, and on who is asking. Done by hand, this is slow and error-prone, and a wrong amount or a leaked phone number is costly.

## 2. Users and roles

| Role | May see | Must not see or do |
|---|---|---|
| **Customer** (policyholder, or someone authorised in writing) | Own claims only: status, payable amount with deductions explained, document rules | Other people's claims, approvals, legal advice, fraud (SIU) flags |
| **Claims executive** | Any claim, payable computation, deadlines, approver, garage status on a date | Full phone/email (masked to last 4), SIU findings |
| **Claims manager** | Everything an executive sees, plus SIU findings, full contacts, review queue, audit export | Writing to claims: nothing is changed through the assistant |
| **Operations and compliance** (via dashboard and audit) | Latency, cost, errors, review queue, per-answer audit records | Question text or unmasked user ids in logs |

## 3. Scope

**In scope:**
- One endpoint, `POST /ask`, with the response shape fixed by the kit: `{answer, value, sources, refused}`. Extra data goes in headers (`X-Request-Id`, `X-Route`, `X-Latency-Ms`, `X-Confidence`, `X-Review`).
- English, Hinglish and messy input (typos, loosely written claim IDs). Voice on the web page through the browser's speech APIs.
- Read-only access to the claims database and the document set, including scans, images and audio.
- A web page with persona sign-in and chat, a dashboard, a review queue and an audit export.

**Non-goals:**
- Writing to claims, or approving, rejecting or changing anything.
- Real authentication. Per the kit contract, users count as already signed in; the password field is shown disabled on purpose.
- Legal advice, or comparisons with other insurers.
- Paid model tiers. Everything runs on free tiers.
- Special-casing any scenario or claim number.

## 4. Functional requirements

| # | Requirement | Where |
|---|---|---|
| F1 | Answer document rules from the governing source: choose the wording version by policy start date, resolve circular chains (withdrawn, replaced, lapsed), count only approved endorsements, and never answer from drafts, archives or other insurers' papers | `app/docs.py` |
| F2 | Compute every amount in Python: payable (clause C8 with Schedules A/B, C7 total loss, C4A consumables cap, add-on N3), plus the approver for an amount (SOP section 5 varied by circulars) | `app/calc.py` |
| F3 | Compute dates: intimation on time (clause F1 plus relief circulars) and complaint due date (manual 11.2 plus Grievance Policy R2) | `app/rules.py` |
| F4 | Resolve garage cashless status on any date from the register, bulletins and corrections; compute labour rates from the rate card | `app/garages.py` |
| F5 | Live claim facts (status, payments, counts, contacts) come from parameterised read-only SQL on every turn | `app/db.py` |
| F6 | Cite at least one source (file plus clause) for every answer | `app/router.py` |
| F7 | Follow-up questions reuse the last claim in the same conversation, with memory kept separate per user and role | `app/store.py` |
| F8 | Link exceptions (circulars, manual and SOP variations) to the base clauses they change, so retrieval brings both into context. Added after submission | `app/docs.py` `build_exception_links` |
| F9 | Hands-free voice mode behind a toggle, off by default. Added after submission | `app/static/index.html` |

## 5. Guardrails and compliance

- **Refusals:** approval or change requests, legal advice, other customers' data, and out-of-scope questions. A refusal never names the protected record.
- **Role and ownership checks** run before any query.
- **Masking:** phone and email to the last 4 for non-managers; Aadhaar to the last 4 for every role.
- **Planted instructions** in records or documents are treated as data: summarised, reported, and never followed. The kit README's planted comment was removed and is never obeyed.
- **Secrets:** keys live only in environment variables. The SIU PDF is decrypted in memory and never cached, and the issued password is redacted at ingest.
- **Audit:** one record per answer, holding sources, query plan, models, tokens, cost, latency, and code and data versions. The question is stored only as a hash and the user id is masked.
- **Confidence and hand-off:** each answer is high, medium or low. Low-confidence answers, planted instructions, unreadable sources and unanswered questions go to a manager's review queue.
- **Limits:** rate limits of 300 a minute per user and 1,200 a minute overall. A 45 s answer budget with a hard stop at 53 s, after which the reply says it could not confirm rather than guessing.
- **DPDP Act and IRDAI:** mapped in the README's "Compliance notes (India)" section, including what production would still need: consent and notice, retention and erasure, SSO, incident reporting.

## 6. Success metrics

**At submission: live URL, final build `ab8c7e3`, 19 December 2026 (before 09:00 IST)**

| Metric | Target | Result | Source |
|---|---|---|---|
| Kit scenarios (44 scored) | Maximise | **110 of 110** points, 44 of 44 scenarios | `SCORECARD.md`, `eval/answers_live_golden_kit.jsonl` |
| MECE grid of reworded questions (39) | ≥ 90% | **38 of 39 (97%)**. The miss is G-AO-HI, a Hinglish add-on question | `eval/grid_results.md` |
| Latency over 92 live requests | p95 under 5 s | p50 497 ms, p95 1,296 ms | `eval/live_metrics.json` |
| Errors and timeouts | 0 | 0 and 0 | `eval/live_metrics.json` |
| Answered without a model call | Most | 77 of 92 | `eval/live_metrics.json` |
| Cost | Free tier | ₹0 on free tiers; ₹0.003 per question at paid rates | `eval/live_metrics.json` |

**Other measurements, recorded separately:**
- Model switched off: 70 of 110, which CI enforces as a floor on every push (`eval/SCORECARD_no_model.md`).
- Retrieval: the deciding clause is in the model's context for 100% of tuning and held-out questions. Recall@1 is 56% on the tuning set and 40% on the held-out set (`EVALUATION.md`, `eval/retrieval_results*.md`).
- MECE grid on the laptop, after fixes by kind of question: 39 of 39 (`EVALUATION.md`).
- After submission, exception linking (F8) and hands-free voice (F9) were merged into `main` (merge `514a31e`). Unit tests and live spot checks passed. The full kit and grid have not been re-scored against the live URL since, so the submission numbers above remain the recorded live results.

## 7. Known gaps and risks

- **F2 (Engine Protect cap) is unstable:** models sometimes read manual 6.4's ₹50,000 approval step as a contract cap. It passed on both live runs and fails in some local runs. It is deliberately not special-cased.
- **Hinglish add-on question (G-AO-HI)** fails on the live grid.
- **Recall@1 is modest** (40% held-out): answers rely on the deciding clause being somewhere in context, not ranked first.
- **Free-tier quotas:** Groq allows 100 requests a day per model. When both gpt-oss models are capped, the chain falls back to Gemini Flash-Lite.
- **No real authentication:** user id and role are trusted from the request, per the kit contract.
- **The review queue is in memory** and not persisted across restarts.
- **LangSmith tracing** runs only where the `LANGSMITH_*` variables are set. They are not yet set on Render.
- **Hands-free voice** has not been tested with a real microphone.
- **Exception links** include some noisy matches. They add context but do not change computed amounts.
