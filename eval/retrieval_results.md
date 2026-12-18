# Retrieval results

Made by `python eval/retrieval_eval.py` over 42 questions in `eval/retrieval_set.jsonl` (39 with a known deciding clause, 3 exclusion checks). No model is called.

## Overall, by retrieval set-up

| Set-up | Recall@1 | Recall@5 | Exclusion checks passed |
|---|---|---|---|
| bm25_raw | 49% | 72% | 0 of 3 |
| bm25_glossary | 44% | 74% | 0 of 3 |
| full | 49% | 77% | 3 of 3 |
| full_context | 49% | 79% (in context) | 3 of 3 |

## By source type (set-up `full_context`, what the model sees)

| Source type | Questions | Recall@1 | In context |
|---|---|---|---|
| text_pdf | 23 | 43% | 83% |
| word | 4 | 50% | 100% |
| spreadsheet | 2 | 100% | 100% |
| markdown | 2 | 100% | 100% |
| scan | 4 | 25% | 25% |
| image | 3 | 67% | 100% |
| audio | 1 | 0% | 0% |

## Misses (set-up `full_context`)

| Question | Type | Deciding source | Top 3 retrieved |
|---|---|---|---|
| R02 | text_pdf | 02_Policy_Wording_Private_Car_v3, clause F1 | 02_Policy_Wording_Private_Car_v3.pdf, clause A1; 02_Policy_Wording_Private_Car_v3.pdf, clause A2; 02_Policy_Wording_Private_Car_v3.pdf, clause C1 |
| R05 | text_pdf | 03_Addon_Covers_Wording, clause N4 | 06_Rate_Tables.xlsx, sheet Depreciation; 16_Motor_Claims_Manual_2026.pdf, section 5.2; 06_Rate_Tables.xlsx, sheet Metal_by_age |
| R11 | text_pdf | Policy_Wording_Private_Car_v, clause G2 | 08_Customer_FAQ.md, What happens to my No Claim Bonus if I make a claim?; 15_Policy_Wording_Private_Car_v5.pdf, clause G1; 02_Policy_Wording_Private_Car_v3.pdf, clause G1 |
| R16 | text_pdf | 16_Motor_Claims_Manual_2026, section 10.3 | 16_Motor_Claims_Manual_2026.pdf, section 1.25; 16_Motor_Claims_Manual_2026.pdf, section 10.1; 16_Motor_Claims_Manual_2026.pdf, section 10.2 |
| R32 | scan | Circular_LS-CL-2026-41,  | Circular_LS-CL-2026-40.pdf, circular LS/CL/2026/40; bulletin_2026-11-23.md, item 1; 16_Motor_Claims_Manual_2026.pdf, section 1.23 |
| R34 | scan | Circular_LS-CL-2026-33,  | Circular_LS-CL-2026-36.pdf, circular LS/CL/2026/36; bulletin_2026-09-14.md, item 1; Circular_LS-CL-2026-23.pdf, circular LS/CL/2026/23 |
| R38 | scan | Authorisation_CL-26-0002846,  | 15_Policy_Wording_Private_Car_v5.pdf, clause F2; 02_Policy_Wording_Private_Car_v3.pdf, clause F2; 01_Policy_Wording_Private_Car_v4.pdf, clause F2 |
| R39 | audio | helpline_recording_0412,  | 13_Helpline_Call_Transcripts.md, Call 3, 22 November 2026: Hinglish caller asking about NCB; 13_Helpline_Call_Transcripts.md, Call 2, 19 November 2026: someone asking about another perso; 13_Helpline_Call_Transcripts.md, Caller: |
