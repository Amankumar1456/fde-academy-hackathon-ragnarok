# Decision log

Every number here comes from a file in this repository: `eval/SCORECARD_no_model.md` (scenario run with no model),
`eval/retrieval_results*.md` and `eval/RETRIEVAL_HISTORY.md` (retrieval runs), or `SCORECARD.md` (live run).

## Decision 1: Python computes every amount, count, status and permission; the model only writes prose

- **Context:** half the scenarios turn on arithmetic (payable amounts under clause C8), a database count, or who may
  see what. A free model that is asked to do arithmetic over retrieved clauses gets amounts wrong, and a model that
  decides access can be talked out of it by a planted instruction.
- **Options:** (a) retrieve everything and let the model answer; (b) let the model write SQL; (c) route by intent to
  deterministic tools (read-only SQL templates, a payable engine, a garage timeline) and use the model only for
  document questions and wording.
- **Chosen because:** with the model switched off entirely (`LLM_MOCK=1`), the assistant still handles 27 of 44
  checked scenarios, **70 of 110 points**, including all seven payable amounts (B4-B7, D5, D6, E1), the counts,
  approvals, masking, every refusal and all Level 4 scenarios (`eval/SCORECARD_no_model.md`, commit 1524805).
  Moving the two date questions out of the model (D8 intimation window with relief circulars; E5 complaint due date)
  took the model-off score from 62 to 70, after the live run showed the model getting them wrong or running out of time. Rates are read from the documents at
  startup (Schedule A and B of each wording, clause C7's 75%, clause C4A's cap, add-on clause N3's claim count, SOP
  section 5's limits), so a changed document changes the answer; nothing is keyed to a claim number.
- **Trade-off:** each new kind of calculation needs code, not just a prompt.
- **Revisit when:** questions arrive that need arithmetic the engine does not model (for example salvage
  deductions); then add a tool, still not free-form model arithmetic.

## Decision 2: chunk by clause and carry metadata, instead of fixed-size page chunks

- **Context:** the scorer and the judges want the deciding clause named (`file, clause C4A`), and the data room
  mixes in drafts, an archive, another insurer's wording, a superseded rate sheet and tracked changes.
- **Options:** (a) page or fixed-window chunks; (b) clause, section, schedule, annexure, sheet and bulletin-item
  chunks, each tagged with doc type, version, effective date, status, region and authority, with rules on top.
- **Chosen because:** on 42 questions of our own, plain BM25 over the chunks puts the deciding clause in the top 5
  for 67% of them and lets a forbidden source (another insurer, the v6 draft, a tracked change) into the top 5 in
  all 3 exclusion checks. Adding the metadata rules lifts that to 82% and passes 3 of 3 exclusions; following
  cross-references (Schedule, clause, section, Annexure C, circular numbers, defined terms) raises the clause in the
  model's context to 85% (commit dae8b3b, `eval/RETRIEVAL_HISTORY.md`).
- **Trade-off:** a chunker per document family; a document with a new layout falls back to page windows.
- **Revisit when:** a new document family arrives whose clause markers the chunker does not recognise.

## Decision 3: embeddings rescue what keyword search misses, instead of fusing the two rankings

- **Context:** keyword search misses paraphrases (H06: "papers for an engine damaged by flood water" against the
  Annexure A table). The usual fix is reciprocal rank fusion of BM25 and embeddings.
- **Options:** (a) BM25 only; (b) reciprocal rank fusion with BGE-small, equal or lowered dense weight; (c) keep
  BM25's order and let embeddings add one chunk BM25 missed, under the same metadata filters.
- **Chosen because:** fusion helped the held-out set (in context 93% to 100%) but hurt the tuning set (100% to 92%,
  recall@1 56% to 44%), because it flattens the scores that the metadata boosts act on. The rescue keeps the tuning
  set unchanged (100% in context, recall@1 56%) and still lifts the held-out set from 93% to 100% in context
  (`eval/RETRIEVAL_HISTORY.md`).
- **Trade-off:** more memory and a little more time per question for the embedding model (still inside the free
  host's 512 MB; switch off with `EMBED=off`); recall@1 on the held-out set stays at 40%, so the right clause is present but often not first.
- **Revisit when:** a reranker is measured; recall@1 is the number to move.

## Decision 4: read scans, photos, screenshots and audio once, and cache the text by file hash

- **Context:** two circulars, a letter and a fax are scans, the field note is a photo, a chat is a screenshot, a
  rate table is an image, and one complaint exists only as a recording. Before reading them, those questions found
  the deciding file 25% (scans), 33% (images) and 0% (audio) of the time.
- **Options:** (a) Tesseract OCR at startup; (b) a vision model and speech-to-text at every request; (c) vision and
  Whisper transcripts made once, stored in `app/media_cache/` keyed by the file's SHA-256, and indexed like any
  other document. The password-protected SIU file is decrypted in memory only and kept manager-only.
- **Chosen because:** after (c), scans, images and audio are all 100% in context on our set (commit 23f5430), and
  startup needs no API call. The fax stays marked unreadable, as the manual (section 2.8) requires.
- **Trade-off:** a changed file needs a fresh extraction; a file whose hash is not cached is reported as not read.
- **Revisit when:** files change often enough that extraction has to run on upload.

## Decision 5: gpt-oss-120b answers first, gpt-oss-20b is the fallback

- **Context:** with 20b first, F1 (towing through endorsement E-07), F2 and E9b failed in local runs. Groq's free
  tier caps each model separately, so the order also decides which daily cap is spent first.
- **Options:** (a) 20b first, 120b as fallback; (b) 120b first, 20b, then Gemini and OpenRouter.
- **Chosen because:** with (b), F1, F2 and E9 all pass on the live runs: **100 of 110** on d63d4da, then **110 of 110**
  on 1524805 (`SCORECARD.md`, `eval/answers_live_final.jsonl`). E9b's fix was partly retrieval: withdrawn circulars now drop out (circular chain resolver).
- **Trade-off:** model answers are slow on the free tier: p95 27.5 s on the routes that call a model, against
  under 0.5 s for routes that never do (`eval/live_metrics.json`). Two live misses (D2, E5) were answer-time-budget
  fallbacks, not wrong answers.
- **Follow-up done:** the date arithmetic behind D8 and E5 now runs in Python (`app/rules.py`), so those answers
  need no model; the chain also skips a model for an hour once it reports its daily cap (commits a907fb1, 1524805).
- **Revisit when:** time-budget fallbacks appear again on the live run.
