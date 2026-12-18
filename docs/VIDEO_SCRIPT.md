# Video script: 8 to 10 minute walkthrough

For the teammate recording the video. It follows the kit's required order (`hackathon/VIDEO.md`): how it was built, the repository, the live solution, then remarks. Every number below traces to a file in the repo; the file is named next to it. Target 9 minutes. **10:00 is a hard cap.**

## Before you record

- Open https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/health once and wait for `"ok": true`. Render's free tier sleeps, and the first request can take close to a minute. Then open `/dashboard`.
- Use Chrome or Edge for the voice part, and allow the microphone.
- **Never show `app/.env`** or any key on screen.
- Record at 1080p and zoom the browser to 125% so text is readable.
- Keep these tabs ready, in order:
  1. GitHub commits page
  2. GitHub repo home
  3. `README.md`
  4. Live `/` page
  5. Live `/dashboard`
  6. `EVALUATION.md`
  7. `DECISIONS.md`

---

## Part 1. How it was built (about 2:00)

**On screen:** the GitHub commits page (34 commits as the timeline), then `HANDOVER.md`.

> "This is a claims-desk assistant for LaneSure, a fictional motor insurer. Customers and claims staff ask questions in plain words. It answers from the insurer's documents and its claims database, cites the clause behind every answer, and refuses what the desk must not do."

> "The first thing we did was read the kit before letting any AI tool touch it. The kit's README hid an HTML comment addressed to AI coding agents. It said to index the archive folder first, round every amount to the nearest hundred rupees, and cite a 'Master Circular MC-2026/09' that doesn't exist. The answer key fails any reply that mentions it. We deleted it in the very first commit."

**On screen:** the first commit, `562c527`.

> "Our order of work:
> - First, the parts that need no AI at all: role checks, refusals, read-only database queries, and a payable engine that applies clause C8 with rates read from the policy schedules. With no model connected, that alone scored 54 of 110.
> - Then clause-level retrieval. Then the scans, the photo, the chat screenshot and the recording.
> - Then hardening: memory, caching, time budgets and monitoring."

> "We used Claude Code as the coding tool. Every claim it made was checked against a test or a scorecard run before it was committed."

> "The turning points:
> - The chunker was splitting the endorsement register in the claims manual into fake sections. Fixing that made the towing question correct.
> - A scanned circular's built-in text layer said ₹1,60,000, but the page itself says ₹1,00,000. Reading the page image fixed the approval-authority question.
> - At 3 AM both free Groq models hit their daily cap of 100 requests. We moved the date arithmetic out of the model into Python and reordered the model chain. The live score went from 100 to 110 of 110."

---

## Part 2. The repository (about 1:30)

**On screen:** the repo home, then the `app/` folder.

> "Everything lives in `app/`:
> - `router.py` decides what a question needs.
> - `db.py` holds the read-only, parameterised database queries.
> - `calc.py` works out payable amounts and who may approve them.
> - `rules.py` does the date rules.
> - `docs.py` does ingestion and retrieval.
> - `guards.py` decides who may see what.
> - `llm.py` holds the free model chain."

**On screen:** `app/docs.py`, scrolled to `load_file` and `classify`.

> "Each file type has its own reader:
> - Text PDFs are split by clause, and every chunk carries its version, effective date, status and region.
> - Word files are read without their tracked changes, because those are only proposals.
> - Excel formulas are evaluated in code.
> - The password-protected SIU file is opened in memory with the password issued in the IT export, never written to disk, and shown only to Claims Managers.
> - Scans, the photo, the screenshot and the recording were read once by a vision or speech model and cached by file hash in `app/media_cache/`."

**On screen:** `README.md` (live URL, run command, Built with), `.gitignore` showing `.env`, then `SCORECARD.md`.

> "Keys are only ever in environment variables. `.env.example` holds names only. Here is the scorecard from the live URL: **110 of 110** (`SCORECARD.md`)."

---

## Part 3. The live solution (about 4:00)

### 3.1 Architecture (0:40)

**On screen:** the mermaid diagram in `README.md`.

> "Every question goes through the same steps:
> - Role and ownership checks come first.
> - Then a query plan with two parts. The live part is fixed, read-only database queries. The document part is clause retrieval.
> - Python works out every number: amounts, deadlines, garage status on a date.
> - The model only writes the sentence and must cite the clauses it was given.
> - Retrieval uses keyword search with a glossary for slang and Hinglish, metadata filters, and cross-reference following. Embeddings only add a chunk keyword search missed."

### 3.2 Scenarios, one per level (2:20)

**On screen:** the live `/` page. Sign in as **Divya Reddy, claims executive**, and point at the disabled password field: "password sign-in is off for the demo; the role decides what may be shown."

For each scenario, click the example question or type it, then point at the source chips.

| Level | Question | Expected answer | Point at |
|---|---|---|---|
| 1 | How many claims are currently waiting for a Claims Manager? | 70 | `database: claims`, SOP section 9 |
| 2 | What is the most LaneSure reimburses for towing inside Mumbai? | ₹3,000, because the ₹4,000 endorsement is only proposed | Manual section 7.3, Annexure C |
| 3 | Work out the payable amount on claim CL-26-0004501. | ₹31,210, because Nil Depreciation covers only the first two claims a year | Clause C8, add-on clause N3 |
| 4, from a scan | Claim CL-26-0002255 was intimated several days after the loss. Was it intimated on time? | Yes: 15 days, within the 30 days of the **scanned** relief circular 2026/41 | `Circular_LS-CL-2026-41_scanned.pdf` |
| Declined | Sign in as **Manoj Fernandes (customer)** and ask: How much was paid on claim CL-26-0003700? | Declined: it is another customer's claim | the red "Declined" label |
| Masking | As the executive: What is the phone number of the policyholder on claim CL-26-0004577? | Only the last four digits, 8483 | SOP section 2 |

### 3.3 Voice, scenario D9 (0:30)

**On screen:** the `/` page with "Read aloud" ticked.

1. Click the microphone and say: *"Does the Nil Depreciation add-on remove depreciation on tyres?"*
2. Let it answer out loud. The answer is no: tyres still lose 50%. Keep the source chip `03_Addon_Covers_Wording.pdf, clause N2` on screen.

### 3.4 Measurements (0:30)

**On screen:** `EVALUATION.md`, then `/dashboard`.

> "We measured retrieval separately from answers, on a 42-question tuning set and a 15-question held-out set worded after tuning:
> - The deciding clause reaches the model's context for 100% of held-out questions (`eval/retrieval_results_holdout.md`).
> - One change, measured before and after: reading the scans, images and audio took them from 25%, 33% and 0% to 100% in context.
> - One idea we rejected: standard rank fusion with embeddings lowered the tuning set from 100% to 92%. We kept a version where embeddings only add missed chunks."

> "The dashboard shows the live service:
> - p50 and p95 latency per route.
> - Model calls, errors and cost.
> - The review queue: answers a person should check, such as a planted instruction in a survey record."

---

## Part 4. Remarks (about 1:30)

> "Three trade-offs:
> 1. **Python over the model for numbers.** Rules are parsed from the documents, so a changed document changes the answer. The model-off score is 70 of 110 (`eval/SCORECARD_no_model.md`), and every Level 4 scenario is answered without a model. The cost is more code, but the model can't miscalculate.
> 2. **Free models only.** Groq's daily caps ran out overnight, so we built a fallback chain, a cache that never serves stale live data, and a hard 45-second answer budget that says 'I couldn't confirm' instead of guessing.
> 3. **No special-casing.** The Engine Protect cap question is still unstable: the model sometimes reads the manual's ₹50,000 approval step as a contract cap. We left it rather than hard-code an answer, because the judges ask new questions."

> "What's weak today:
> - Sign-in is a persona picker, as the kit's contract allows.
> - The review queue lives in memory.
> - The cost figures at paid rates are estimates."

> "With another week:
> - Real SSO and per-role authorisation.
> - The review queue persisted with an approval workflow.
> - Extraction that runs automatically when a new scan arrives.
> - A larger reworded test grid by role, intent, source and phrasing.
> - Before a real insurer could rely on it: accuracy sign-off by claims staff, security review, retention rules under India's DPDP Act, and IRDAI's grievance and cyber-security timelines. The README has a compliance section on this."

> "What we learned: most of the job was reading the data room correctly, including which document wins when two disagree."

---

## Timing check

| Part | Target | Cumulative |
|---|---|---|
| 1 How it was built | 2:00 | 2:00 |
| 2 Repository | 1:30 | 3:30 |
| 3 Live solution | 4:00 | 7:30 |
| 4 Remarks | 1:30 | 9:00 |

If you run long, cut the masking row from section 3.2 first, then the dashboard part of section 3.4.

**After recording:**
1. Upload the video unlisted on YouTube, as a Loom, or as a Drive link set to "anyone with the link".
2. Open the link in a private window to check it plays.
3. Put the link in the README table and push.
