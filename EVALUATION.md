# Evaluation

Every number below comes from a file in this repository, named next to it.

## Scorecard

[Live run against the deployed URL: points by level from `SCORECARD.md`, the scenarios that still fail and why.
Filled in after the final deploy.]

Without any model (`LLM_MOCK=1`), the assistant handles 25 of 44 checked scenarios, **62 of 110 points**: Level 1
6 of 7, Level 2 10 of 28, Level 3 30 of 51, Level 4 16 of 24 (`eval/SCORECARD_no_model.md`). Those points come from
the parts that never ask a model: database counts, the payable engine, approval authority, the garage timeline,
access checks, masking and refusals. The gap to the live score is what the model adds on document questions.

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

## One improvement you measured

| What you changed | Points before | Points after | Kept? |
|---|---|---|---|
| Model on, against model off (same code) | 62 of 110 (`eval/SCORECARD_no_model.md`) | [live, from `SCORECARD.md`] | Yes |

## Anything else you measured

[Answer time p50 and p95 per route, model calls, cache hits and cost per answer from `GET /metrics` on the live
service after the scorecard run. Filled in after the final deploy.]
