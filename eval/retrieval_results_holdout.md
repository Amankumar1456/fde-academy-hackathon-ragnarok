# Retrieval results

Made by `python eval/retrieval_eval.py retrieval_holdout` over 15 questions in `eval/retrieval_holdout.jsonl` (15 with a known deciding clause, 0 exclusion checks). No model is called.

## Overall, by retrieval set-up

| Set-up | Recall@1 | Recall@5 | Exclusion checks passed |
|---|---|---|---|
| bm25_raw | 40% | 60% | 0 of 0 |
| bm25_glossary | 33% | 60% | 0 of 0 |
| full | 40% | 93% | 0 of 0 |
| full_context | 40% | 100% (in context) | 0 of 0 |
| pipeline | 40% | 100% (in context) | 0 of 0 |

## By source type (set-up `pipeline`, what the model sees)

| Source type | Questions | Recall@1 | In context |
|---|---|---|---|
| text_pdf | 13 | 31% | 100% |
| word | 1 | 100% | 100% |
| spreadsheet | 1 | 100% | 100% |

## Misses (set-up `pipeline`)

| Question | Type | Deciding source | Top 3 retrieved |
|---|---|---|---|
