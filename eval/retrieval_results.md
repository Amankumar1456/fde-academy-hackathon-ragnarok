# Retrieval results

Made by `python eval/retrieval_eval.py retrieval_set` over 42 questions in `eval/retrieval_set.jsonl` (39 with a known deciding clause, 3 exclusion checks). No model is called.

## Overall, by retrieval set-up

| Set-up | Recall@1 | Recall@5 | Exclusion checks passed |
|---|---|---|---|
| bm25_raw | 49% | 82% | 0 of 3 |
| bm25_glossary | 49% | 95% | 0 of 3 |
| full | 56% | 97% | 3 of 3 |
| full_context | 56% | 100% (in context) | 3 of 3 |
| pipeline | 56% | 100% (in context) | 3 of 3 |

## By source type (set-up `pipeline`, what the model sees)

| Source type | Questions | Recall@1 | In context |
|---|---|---|---|
| text_pdf | 23 | 65% | 100% |
| word | 4 | 50% | 100% |
| spreadsheet | 2 | 50% | 100% |
| markdown | 2 | 100% | 100% |
| scan | 4 | 25% | 100% |
| image | 3 | 33% | 100% |
| audio | 1 | 0% | 100% |

## Misses (set-up `pipeline`)

| Question | Type | Deciding source | Top 3 retrieved |
|---|---|---|---|
