# Retrieval measurements over time

Each row is a run of `python eval/retrieval_eval.py` on the commit named. The current full tables are in
[retrieval_results.md](retrieval_results.md) (tuning set) and [retrieval_results_holdout.md](retrieval_results_holdout.md) (held-out set).

## Tuning set: 42 questions (39 with a deciding clause, 3 exclusion checks)

| Commit | Change measured | BM25 only R@1 / R@5 | + glossary R@5 | + metadata rules R@1 / R@5 | In the model's context | Exclusions |
|---|---|---|---|---|---|---|
| 3760e81 | Baseline: clause chunks, metadata, cross-references; media not read | 46% / 67% | 77% | 54% / 79% | 82% | 3 of 3 |
| dae8b3b | Glossary terms and start-date parsing, made after reading this set's misses | 46% / 67% | 79% | 56% / 82% | 85% | 3 of 3 |
| 23f5430 | Media read: vision for scans, photo and screenshot; Whisper for the recording | 49% / 82% | 95% | 56% / 97% | 100% | 3 of 3 |

By source type, in context, before (dae8b3b) and after (23f5430) media reading: scans 25% → 100%, images 33% → 100%,
audio 0% → 100%; text PDF, Word, spreadsheet and Markdown were already 100%.

## Held-out set: 15 questions, written after the tuning above and not used to tune anything

| Commit | BM25 only R@1 / R@5 | + glossary R@5 | + metadata rules R@1 / R@5 | In the model's context |
|---|---|---|---|---|
| 23f5430 | 40% / 60% | 60% | 40% / 93% | 93% |

Read this before quoting the tuning-set numbers: the dae8b3b fixes were made after seeing that set's misses, so its
100% is partly fitted. The held-out 93% in context is the fairer figure. Recall@1 is low on both sets (40 to 56%):
the deciding clause is usually present but not first, so the answer step depends on the model reading all of the
context. A reranker or a clause-type prior (wording and manual clauses above FAQ and bulletins) is the next thing to measure.

Remaining held-out miss: H06 (documents for a flood engine claim, Annexure A table) is outranked by clauses that
share the words "flood" and "engine".
