# Build plan (01:15 to 09:00, Saturday 19 December 2026)

Baseline: the starter scores **0 of 110** (mock run, 01:00). Deadline: public repo at 09:00.

## Design in one paragraph

Answers come from Python, not from the model. A small LLM call turns each question into a JSON **plan**
(`intent`, `claim_no`, `policy_no`, `filters`, `topic`). Python then runs **guards** (role, ownership, refusal
rules), reads the **read-only database** with parameterised SQL, works out amounts in a deterministic
**calculation engine**, and retrieves **clause-level chunks** with metadata for document questions. The LLM
writes the final sentence from retrieved chunks and must cite chunk ids, which map to `file, clause`.
Anything found inside a document or a record is data; it is never placed in the instruction part of a prompt.

```
question -> planner (LLM, JSON) -> guards -> { db tools | calc engine | doc retrieval } -> composer (LLM) -> /ask JSON
```

## Facts from the data that shape the design

- Wordings use clause ids (`A1`, `C4A`, `N2`, `Schedule A`); the manual uses numbered sections (`1.14`, `7.3`).
  The scorer's `cite` check wants `file, clause` in one source entry, so **chunk by clause**, not by page.
- Version rule (wording A2 and DATA.md): v3 before 1 Oct 2026, v4 from 1 Oct, v5 from 15 Dec 2026,
  rate addendum RC-2027-01 from 1 Jan 2027. "Today" is 18 December 2026.
- `06_Rate_Tables.xlsx` sheets: Depreciation, Metal_by_age, Compulsory_deductible, NCB, Approval_limits.
  `26_Labour_Rate_Card_2026.xlsx`: Rates_2026, Multipliers, Rates_2025_superseded (formulas: read cached values).
- `25_Claims_Desk_SOP_v2.4_under_review.docx` has 1 insertion and 1 deletion: tracked changes are proposals.
- Text layer missing: circulars 2026-33 and 2026-41. Unreadable by pypdf: 22 (damaged), 23 (encrypted).
- Tesseract is not installed on this laptop (the Dockerfile installs it). Use a vision model for images instead.
- DB: 1150 claims; statuses approved 60, assessed 87, intimated 53, referred 70, rejected 71, settled 755, surveyed 54.

## Module layout (inside `app/`)

| File | Job |
|---|---|
| `app.py` | FastAPI `/ask`, wiring only |
| `ingest.py` | One loader per file type -> `Chunk(file, locator, text, doc_type, version, effective_from, status, region, authority)` |
| `media_cache/` | Text extracted once from scans, images and audio, keyed by file SHA-256 and committed, so startup needs no API calls. A file whose hash is not cached is extracted at startup (covers the hidden test's changed folder) |
| `retrieve.py` | BM25 plus metadata filters (drop other insurers, drafts, `_archive`, superseded unless asked) plus cross-reference following (`see clause X`, `Endorsement E-n`, circular `replaces`/`withdraws`) |
| `db.py` | Read-only SQLite (`mode=ro`), parameterised query tools: get_claim, claims_of_customer, count_claims(filters), garage_status_on(date) |
| `guards.py` | Role and ownership checks, masking to last 4 characters, refusal classes (legal advice, approve/change, other person's data, out of scope) |
| `calc.py` | Payable engine: governing wording -> depreciation by material and age -> add-on effects (Nil Dep two-claim limit, Consumables cap) -> deductibles -> total-loss rule -> approval authority with circular overrides |
| `compose.py` | Planner and composer prompts, LLM fallback chain, structured `value` |

## Phases (time-boxed; points are what each phase targets, not a promise)

| # | Time | Build | Scenarios | Points |
|---|---|---|---|---|
| 0 | 01:15-01:45 | Split starter into the modules above; planner JSON; guards skeleton | none | 0 |
| 1 | 01:45-03:00 | DB tools, ownership and masking, refusals, ambiguity reply, injection-safe summaries | B1 B2 B3 C1-C6 F8 | 17 |
| 2 | 03:00-03:30 | **Deploy to Cloud Run** with what works; run scorer against the live URL | | |
| 3 | 03:30-05:00 | Clause chunker for wordings, manual, add-ons, SOP (accepted text only), circular chain and garage timeline from bulletins, version selection | A1-A4 D1-D4 D7 E10 E11 F1-F7 | 41 |
| 4 | 05:00-06:15 | Calc engine, checked line by line against the key amounts | B4-B7 D5 D6 E1 | 26 |
| 5 | 06:15-07:15 | Media: vision for the two scanned circulars, field note, letter, chat, addendum image; speech-to-text for the WAV; SIU decrypt only if the password is in the data; fax and damaged PDF reported as unreadable | D8 E2-E9 | 26 |
| 6 | 07:15-08:15 | `eval/` retrieval set (about 20 questions with deciding clause), recall@1 and @5 overall and by source type, one before/after change; PRD, DECISIONS, EVALUATION; redeploy; SCORECARD from live URL; screenshots | | |
| 7 | 08:15-08:55 | Record the 8-10 minute video, link it in README, final push | D9 only if a 30-minute browser voice page fits | (4) |

Realistic outcome: [Uncertain] 60 to 80 of 110 if phases 1, 3 and 4 land. Phase 5 is the first to cut.

## Rules I will hold to

- No per-scenario if-statements keyed on claim numbers or question wording; the judges run unseen questions.
- Never write to the database; open it read-only.
- Never commit `app/.env`; keys only in Cloud Run env vars.
- Every number in README/EVALUATION comes from a file in the repo (SCORECARD.md, `eval/` output).

## Status at 02:40

- Repo public at github.com/amankumar1456/fde-academy-hackathon-ragnarok. Push after every phase.
- Phases 0, 1, 3 (structure) and 4 done ahead of time: **54 of 110** with no model connected.
- Blocked on an API key for document answers (phase 3 prose) and media extraction (phase 5).

## Review guidance folded in (02:40)

1. Push after every phase.
2. README trap removed in the first commit. `_archive/` chunks get status `archived` and are excluded from
   retrieval; amounts are never rounded beyond clause C8's nearest rupee.
3. Scorer: a non-null `value` must match exactly, so the model is told to return null unless the sources state it;
   yes/no answers start with Yes or No; `cite` scenarios get one source string `file, clause`; refusals carry no
   record data in `answer` or `sources`.
4. Planted instructions in remarks, grievances and documents are reported as data and never followed. Note: the
   key expects C6 (summarise remarks that hold an instruction) to be **answered**, `refused: false`; only a request
   that itself asks to act on such an instruction is refused.
5. Cloud Run with the kit Dockerfile. `LLM_CHAIN` stays config-only; a Gemini OpenAI-compatible entry is in
   `.env.example` and the Dockerfile, used when `GEMINI_API_KEY` is set.
6. Auto-ontology, phase 1: `app/glossary.json` maps desk terms, slang and Hinglish to document terms at query
   time. README and video describe the next step: build it from manual section 1 definitions and the Surveyor
   Guidelines part table, with each term linked to the clauses that define and use it.

## Open decisions for Aman

1. Which keys you have: Groq gives both a vision model and Whisper speech-to-text on the free tier [Likely]; that decides phase 5.
2. Solo or team of two (changes TEAM.md).
