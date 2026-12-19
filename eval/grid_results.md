# MECE test grid results

Answers: `eval/grid_answers_live.jsonl`. Built by `eval/grid.py`; expected values from direct SQL and hand-checked clauses.

| Axis | Value | Passed | Of | Rate |
|---|---|---|---|---|
| all | all | 38 | 39 | 97% |
| intent | calculation | 2 | 2 | 100% |
| intent | fact | 17 | 18 | 94% |
| intent | refuse | 9 | 9 | 100% |
| intent | status | 10 | 10 | 100% |
| phrasing | exact | 12 | 12 | 100% |
| phrasing | hinglish | 3 | 4 | 75% |
| phrasing | messy | 5 | 5 | 100% |
| phrasing | plain | 18 | 18 | 100% |
| source | add-on | 3 | 4 | 75% |
| source | database | 11 | 11 | 100% |
| source | manual/circular | 9 | 9 | 100% |
| source | none | 9 | 9 | 100% |
| source | wording | 6 | 6 | 100% |
| who | claims_executive | 24 | 25 | 96% |
| who | claims_manager | 4 | 4 | 100% |
| who | customer | 10 | 10 | 100% |

## Failures

| Case | Why it failed | Expected because |
|---|---|---|
| G-AO-HI | wrong answer | N2: batteries still depreciated |
