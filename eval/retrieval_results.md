# Retrieval results

Made by `python eval/retrieval_eval.py` over 42 questions in `eval/retrieval_set.jsonl` (39 with a known deciding clause, 3 exclusion checks). No model is called.

## Overall, by retrieval set-up

| Set-up | Recall@1 | Recall@5 | Exclusion checks passed |
|---|---|---|---|
| bm25_raw | 46% | 67% | 0 of 3 |
| bm25_glossary | 46% | 77% | 0 of 3 |
| full | 54% | 79% | 3 of 3 |
| full_context | 54% | 82% (in context) | 3 of 3 |

## By source type (set-up `full_context`, what the model sees)

| Source type | Questions | Recall@1 | In context |
|---|---|---|---|
| text_pdf | 23 | 61% | 96% |
| word | 4 | 50% | 100% |
| spreadsheet | 2 | 50% | 100% |
| markdown | 2 | 100% | 100% |
| scan | 4 | 25% | 25% |
| image | 3 | 33% | 33% |
| audio | 1 | 0% | 0% |

## Misses (set-up `full_context`)

| Question | Type | Deciding source | Top 3 retrieved |
|---|---|---|---|
| R02 | text_pdf | 02_Policy_Wording_Private_Car_v3, clause F1 | 02_Policy_Wording_Private_Car_v3.pdf, clause A1; 02_Policy_Wording_Private_Car_v3.pdf, clause A2; 02_Policy_Wording_Private_Car_v3.pdf, clause C1 |
| R32 | scan | Circular_LS-CL-2026-41,  | Circular_LS-CL-2026-40.pdf, circular LS/CL/2026/40; bulletin_2026-11-23.md, item 1; 16_Motor_Claims_Manual_2026.pdf, section 1.23 |
| R34 | scan | Circular_LS-CL-2026-33,  | Circular_LS-CL-2026-36.pdf, circular LS/CL/2026/36; bulletin_2026-09-14.md, item 1; Circular_LS-CL-2026-23.pdf, circular LS/CL/2026/23 |
| R36 | image | SV-26-0002811_field_note,  | 16_Motor_Claims_Manual_2026.pdf, section 4.6; 16_Motor_Claims_Manual_2026.pdf, section 1.17; SV-26-0002811_field_note.jpg, whole file |
| R37 | image | chat_screenshot_CL-26-0001886,  | chat_screenshot_CL-26-0001886.png, whole file; 16_Motor_Claims_Manual_2026.pdf, section 1.16; 16_Motor_Claims_Manual_2026.pdf, section 3.6 |
| R38 | scan | Authorisation_CL-26-0002846,  | 15_Policy_Wording_Private_Car_v5.pdf, clause F2; 13_Helpline_Call_Transcripts.md, Agent:; 08_Customer_FAQ.md, Who can call about my claim? |
| R39 | audio | helpline_recording_0412,  | 13_Helpline_Call_Transcripts.md, Call 3, 22 November 2026: Hinglish caller asking about NCB; 13_Helpline_Call_Transcripts.md, Call 2, 19 November 2026: someone asking about another perso; 13_Helpline_Call_Transcripts.md, Caller: |
