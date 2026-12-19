# MECE test grid results

Answers: `eval/grid_answers.jsonl`. Built by `eval/grid.py`; expected values from direct SQL and hand-checked clauses.

| Axis | Value | Passed | Of | Rate |
|---|---|---|---|---|
| all | all | 39 | 39 | 100% |
| intent | calculation | 2 | 2 | 100% |
| intent | fact | 18 | 18 | 100% |
| intent | refuse | 9 | 9 | 100% |
| intent | status | 10 | 10 | 100% |
| phrasing | exact | 12 | 12 | 100% |
| phrasing | hinglish | 4 | 4 | 100% |
| phrasing | messy | 5 | 5 | 100% |
| phrasing | plain | 18 | 18 | 100% |
| source | add-on | 4 | 4 | 100% |
| source | database | 11 | 11 | 100% |
| source | manual/circular | 9 | 9 | 100% |
| source | none | 9 | 9 | 100% |
| source | wording | 6 | 6 | 100% |
| who | claims_executive | 25 | 25 | 100% |
| who | claims_manager | 4 | 4 | 100% |
| who | customer | 10 | 10 | 100% |

## Failures

| Case | Why it failed | Expected because |
|---|---|---|
| none | | |
