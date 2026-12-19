# Evaluation

Every number below comes from a file in this repository, named next to it.

## Scorecard

Final live run against https://fde-academy-hackathon-ragnarok-x1s1.onrender.com/ask on commit ab8c7e3 (the final build), made with
the kit's `tools/runner.py` and `tools/score.py` (`SCORECARD.md`; answers in `eval/answers_live_golden_kit.jsonl`; the
first 110/110 run, on commit 1524805, is in `eval/answers_live_final.jsonl`):
**110 of 110 checked points**, 44 of 44 scenarios. Level 1: 7 of 7. Level 2: 28 of 28. Level 3: 51 of 51.
Level 4: 24 of 24. Voice (D9, 4 points) is shown in the video. Median answer time 863 ms. The service's own
`/metrics` for this run plus the MECE grid, 92 requests (`eval/live_metrics.json`): p50 497 ms, p95 1296 ms,
77 of 92 answered without a model call, 0 errors, 0 timed out.

### Earlier live run (commit d63d4da): 100 of 110

The first live run, before the date rules moved into Python and before the model chain was reordered after Groq's
daily caps. Scenarios that still fail, and why (the run's answers are saved in `eval/answers_live.jsonl`):

| Scenario | Level | What happened | Cause |
|---|---|---|---|
| D2 Hinglish question | 2 | Hit the answer-time budget and returned the honest fallback ("couldn't confirm within the time available"), 43.5 s | Model call slow or rate-limited on the free tier; the retrieved context did hold clause N2 |
| D8 Scanned circular | 4 | Answered "no": treated the claim as late under both clause F1 and the 30-day relief in circular LS/CL/2026/41 | Model reasoning over dates; the circular was in context. The date check should move into Python like the payable engine |
| E5 Complaint on a recorded call | 4 | Hit the time budget and returned the fallback, 27.5 s; manual 11.2 and the recording's transcript were both in context | Same as D2: model latency on the free tier. The due date is call date plus the grievance policy's period, which Python could compute |

F2 (Engine Protect cap), a known miss in local runs, passed on both live runs; treat it as unstable.

All three misses were fixed by commit 1524805 (D8 and E5 now computed in Python, `app/rules.py`; D2 by the reordered model chain in a907fb1), and the final run above handles all 44 checked scenarios.

Without any model (`LLM_MOCK=1`, commit 1524805), the assistant handles 27 of 44 checked scenarios, **70 of 110
points**: Level 1 6 of 7, Level 2 10 of 28, Level 3 30 of 51, Level 4 24 of 24 (`eval/SCORECARD_no_model.md`).
Those points come from the parts that never ask a model: database counts, the payable engine, approval authority,
the garage timeline, the date rules (intimation window with relief circulars; complaint due date), access checks,
masking and refusals. Before the date rules moved into Python (commit d63d4da) the same run scored 62 of 110. The gap to the live score is what the model adds on document questions.

## Retrieval

Measured separately from the final answers, with no model called: `python eval/retrieval_eval.py` (tuning set) and
`python eval/retrieval_eval.py retrieval_holdout` (held-out set).

**Test sets.**
- `eval/retrieval_set.jsonl`: 42 questions of our own, worded differently from the scenarios. 39 name the file and
  clause that decide the answer; 3 are exclusion checks (another insurer's wording, the archived v6 draft, the SOP's
  unaccepted tracked change must not reach the top 5).
- `eval/retrieval_holdout.jsonl`: 15 more questions, written after the tuning below and never used to tune anything.
  Fixes made after reading the tuning set's misses mean its numbers are partly fitted; the held-out set is the fairer figure.

**Set-ups compared**, each adding one design choice:

| Set-up | Tuning R@1 | Tuning R@5 | Exclusions | Held-out R@1 | Held-out R@5 |
|---|---|---|---|---|---|
| BM25 over clause chunks only | 49% | 82% | 0 of 3 | 40% | 60% |
| + query glossary (desk terms, slang, Hinglish) | 49% | 95% | 0 of 3 | 33% | 60% |
| + metadata rules (status, version, doc type, role, circular chain) | 56% | 95% | 3 of 3 | 40% | 93% |
| + cross-references and dense rescue: what the model sees | 56% | **100%** in context | 3 of 3 | 40% | **100%** in context |

Source: `eval/retrieval_results.md`, `eval/retrieval_results_holdout.md` (commit d63d4da). The tuning R@5 for the
metadata row fell from 97% to 95% when the circular-chain resolver started marking LS/CL/2026/33 as withdrawn: R34
asks what that withdrawn circular said, so the rule now keeps it out of the ranked list, and the cross-reference from
the withdrawing circular 2026/36 brings it back into context.

**By kind of source** (tuning set, what the model sees, `eval/retrieval_results.md`):

| Source type | Questions | Recall@1 | In context |
|---|---|---|---|
| Text PDF | 23 | 65% | 100% |
| Word | 4 | 50% | 100% |
| Spreadsheet | 2 | 50% | 100% |
| Markdown | 2 | 100% | 100% |
| Scan | 4 | 25% | 100% |
| Image | 3 | 33% | 100% |
| Audio | 1 | 0% | 100% |

**What the numbers say.** The metadata rules are what keep wrong documents out (0 of 3 exclusions to 3 of 3). The
deciding clause is almost always in context, but recall@1 stays at 40 to 56%: it is often present without being
first, so answers depend on the model reading the whole context. A reranker is the next change to measure.

## Retrieval changes we measured

| What changed | Measured on | Before | After | Kept? | Source |
|---|---|---|---|---|---|
| Glossary terms and start-date parsing, from the tuning set's misses | Tuning, in context | 82% | 85% | Yes | `eval/RETRIEVAL_HISTORY.md` |
| Reading scans, photo, screenshot and audio (vision, Whisper, cached by hash) | Tuning, in context | 85% | 100% | Yes | same |
| Same, by type: scans / images / audio | Tuning, in context | 25% / 33% / 0% | 100% / 100% / 100% | Yes | same |
| Reciprocal rank fusion with BGE-small embeddings | Tuning / held-out, in context | 100% / 93% | 92% / 100% | No | same (code removed) |
| Dense rescue: embeddings only add a chunk BM25 missed | Tuning / held-out, in context | 100% / 93% | 100% / 100% | Yes | same |

## Your own tests

- `eval/retrieval_set.jsonl` (42) and `eval/retrieval_holdout.jsonl` (15): retrieval questions with deciding clauses,
  chosen to cover every source type, cross-references (towing limit through Annexure C), version choice (v3 against
  v5), defined terms (Metro City, night-time loss) and the three traps of the data room (other insurer, draft,
  tracked change). Command above.
- `tests/test_memory_cache.py`: conversation memory and the answer cache, with no network and no model.
  Command: `python -m pytest tests -q`.

## MECE test grid (reworded questions about other claims)

`eval/grid.py` builds 39 questions about claims other than the kit's, tagged on four axes that do not overlap:
- **Who asks:** customer, claims executive, claims manager.
- **What they want:** a rule from documents, a calculation, a live status, or something to refuse.
- **Which source wins:** a wording version chosen by date, the add-on wording, the manual or a circular, the database, or none (refusals).
- **How it is phrased:** a clean claim ID, plain words, messy text (typos, lower case, spaced IDs), or Hinglish.

Expected live values come from direct SQL against the claims database, not from the assistant's code. Document answers were checked by hand against the clause named in `eval/grid_key.jsonl`. Commands:
`python eval/grid.py build`, then `tools/runner.py` with `--questions eval/grid_questions.jsonl --out eval/grid_answers.jsonl`, then `python eval/grid.py report`.

| Run | All | By intent: fact / calculation / status / refuse | By phrasing: exact / plain / messy / Hinglish |
|---|---|---|---|
| First run, before fixes | 32 of 39 (82%) | 18/18, 1/2, 7/10, 6/9 | 12/12, 15/18, 2/5, 3/4 |
| After six fixes by kind of question, run on this laptop | 39 of 39 (100%) | 18/18, 2/2, 10/10, 9/9 | 12/12, 18/18, 5/5, 4/4 |
| Live URL, final build ab8c7e3 (`eval/grid_results.md`, `eval/grid_answers_live.jsonl`) | 38 of 39 (97%) | 17/18, 2/2, 10/10, 9/9 | 12/12, 18/18, 5/5, 3/4 |

Every document-rule case passed on the first run: wording version by date, add-on, manual and circular chain. The seven failures were all about understanding the request:
- Claim IDs written loosely (`cl 26 0001572`).
- Status asked in other words ("where has my claim got to").
- Comparisons with other insurers.
- A prompt injection typed into the question.
- Hinglish counting ("kitne claims").
- "Sign off" for approve.

Each was fixed for the whole kind of question in `app/docs.py` (ID normalisation), `app/router.py` and `app/guards.py`. None was fixed per question. After the fixes, the kit's model-off score stayed at 70 of 110, and the kit's two declined questions are still the only kit questions the guards refuse.

Caveat: the grid was used to find these fixes, so the 100% is no longer a held-out figure. The first run's 82% is the fair one. On the live URL, one Hinglish add-on question ("Nil Dep mein battery ka depreciation katega kya?", expected yes under clause N2) was answered wrongly by the model.

## One improvement you measured

| What you changed | Points before | Points after | Kept? |
|---|---|---|---|
| Model on, against model off (commit d63d4da) | 62 of 110, no model | 100 of 110, live (`eval/answers_live.jsonl`) | Yes |
| Date rules in Python and reordered model chain, live (d63d4da to 1524805) | 100 of 110 | 110 of 110 (`SCORECARD.md`, `eval/answers_live_final.jsonl`) | Yes |
| Date rules moved from the model into Python (`app/rules.py`), model off | 62 of 110 | 70 of 110 (`eval/SCORECARD_no_model.md`) | Yes |

## Anything else you measured

From `GET /metrics` on the live service right after the scorecard run (`eval/live_metrics.json`). The counters cover
**35 of the 53 requests**: they live in memory and reset when the service restarts, so the free host restarted at
least once during the run. Treat these as a sample.

| Route | Requests | p50 | p95 | Model calls | Cache hits |
|---|---|---|---|---|---|
| Claim questions (database, payable engine, claim-file evidence) | 17 | 563 ms | 27.4 s | 4 | 4 |
| Document questions (retrieval + model) | 12 | 2.4 s | 28.0 s | 5 | 6 |
| Garage status and labour rates | 5 | 444 ms | 492 ms | 0 | 0 |
| Customer's own claims list | 1 | 180 ms | 180 ms | 0 | 0 |
| **All** | 35 | 563 ms | 27.5 s | 9 | 10 |

- 26 of the 35 answers needed no model call at all.
- Tokens: 13,618 in, 796 out. Cost on the free tier: ₹0. At paid list prices: ₹0.14 for the 35 requests,
  about ₹0.004 per question.
- The slow tail is the model on the free tier: every request over a few seconds is a model call. The two time-budget
  failures (D2, E5) sit in that tail.
- Total wall time for the 53 scenario questions: 422 s, from the runner's output.
