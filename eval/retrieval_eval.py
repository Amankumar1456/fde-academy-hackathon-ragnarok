"""Retrieval evaluation, separate from final answers (EVALUATION.md asks for it).

For each question in eval/retrieval_set.jsonl, the deciding file and clause are known. The script asks how often that
chunk is ranked first (recall@1) and within the top 5 (recall@5), under four retrieval set-ups, so each design choice
is measured on its own:

  1. bm25_raw       BM25 over clause chunks only: no glossary expansion, no metadata rules
  2. bm25_glossary  + query expansion from app/glossary.json (desk terms, slang, Hinglish)
  3. full           + metadata rules: drafts, archive, other insurers, superseded sheets and tracked changes dropped;
                      governing wording boosted when the question pins a version
  4. full_context   what the model actually sees: top 6 from `full` + cross-references followed by docs.expand()
                      (scored as "in context", any position)

"exclusion" questions pass when no forbidden document (another insurer, a draft, a tracked change) is in the top 5.

Run from the repository folder:  python eval/retrieval_eval.py   (writes eval/retrieval_results.md and .json)
Held-out set, written after tuning and never used for it:  python eval/retrieval_eval.py retrieval_holdout
No model and no API key are used: this measures retrieval only.
"""
import json
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
os.environ.setdefault("LLM_MOCK", "1")

import docs  # noqa: E402
from config import TODAY  # noqa: E402

TYPES = ["text_pdf", "word", "spreadsheet", "markdown", "scan", "image", "audio"]


def norm(s):
    return " ".join(str(s).lower().replace("_", " ").split())


def is_gold(chunk, gold):
    if chunk.status == "unreadable":  # a "could not be read" placeholder names the file but holds none of its content
        return False
    return any(norm(f) in norm(chunk.file) and norm(loc) in norm(chunk.locator) for f, loc in gold)


def forbidden(chunk, forbid):
    return any(norm(x) in norm(chunk.cite) for x in forbid)


def bm25_raw(q, wording=None, k=5):
    scores = docs._INDEX.get_scores(docs.tokens(q, expand=False))
    order = sorted((i for i in range(len(docs.CHUNKS)) if scores[i] > 0), key=lambda i: -scores[i])
    return [docs.CHUNKS[i] for i in order[:k]]


def bm25_glossary(q, wording=None, k=5):
    scores = docs._INDEX.get_scores(docs.tokens(q, expand=True))
    order = sorted((i for i in range(len(docs.CHUNKS)) if scores[i] > 0), key=lambda i: -scores[i])
    return [docs.CHUNKS[i] for i in order[:k]]


def full(q, wording=None, k=5):
    return docs.search(q, k=k, role="claims_executive", wording=wording)


def full_context(q, wording=None, k=5):
    hits = docs.search(q, k=6, role="claims_executive", wording=wording)
    return hits + docs.expand(hits, wording=wording, role="claims_executive")


CLAIM = re.compile(r"\bCL-\d{2}-\d{7}\b", re.I)


def pipeline(q, wording=None, k=5):
    """full_context plus, for a question naming a claim, every usable chunk that names that claim number: letters,
    recordings, field notes and chats are part of the claim file (manual 13.2). This mirrors app/router.py."""
    hits = full_context(q, wording, k)
    m = CLAIM.search(q)
    if m:
        seen = {id(h) for h in hits}
        hits += [c for c in docs.CHUNKS if id(c) not in seen and c.status not in docs.EXCLUDED | {"restricted", "unreadable"}
                 and m.group(0).upper() in (c.file + " " + c.text).upper()]
    return hits


SETUPS = [("bm25_raw", bm25_raw), ("bm25_glossary", bm25_glossary), ("full", full), ("full_context", full_context),
          ("pipeline", pipeline)]
IN_CONTEXT = {"full_context", "pipeline"}


def main():
    set_name = sys.argv[1] if len(sys.argv) > 1 else "retrieval_set"  # or retrieval_holdout
    out_name = "retrieval_results" if set_name == "retrieval_set" else set_name.replace("retrieval_", "retrieval_results_")
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "eval", set_name + ".jsonl"), encoding="utf-8") if l.strip()]
    results, per_q = {}, []
    for name, fn in SETUPS:
        stats = defaultdict(lambda: {"n": 0, "r1": 0, "r5": 0})
        excl = {"n": 0, "ok": 0}
        for r in rows:
            # as in router.document_question: the wording the question pins, else the one in force today
            wording = r.get("wording") or (docs.governing_wording(TODAY) or [None])[0]
            hits = fn(r["question"], wording)
            if r["type"] == "exclusion":
                ok = not any(forbidden(h, r["forbid"]) for h in hits[:5])
                excl["n"] += 1
                excl["ok"] += ok
                if name == "full":
                    per_q.append({"id": r["id"], "type": r["type"], "pass": ok, "top": [h.cite for h in hits[:3]]})
                continue
            top5 = hits if name in IN_CONTEXT else hits[:5]
            r1 = bool(hits) and is_gold(hits[0], r["gold"])
            r5 = any(is_gold(h, r["gold"]) for h in top5)
            for key in ("all", r["type"]):
                stats[key]["n"] += 1
                stats[key]["r1"] += r1
                stats[key]["r5"] += r5
            if name == "pipeline":
                per_q.append({"id": r["id"], "type": r["type"], "r1": r1, "in_context": r5,
                              "gold": r["gold"][0], "top": [h.cite for h in hits[:3]]})
        results[name] = {"by_type": {k: dict(v) for k, v in stats.items()}, "exclusion": excl}

    pct = lambda a, b: f"{100 * a / b:.0f}%" if b else "n/a"
    out = ["# Retrieval results", "",
           f"Made by `python eval/retrieval_eval.py {set_name}` over {len(rows)} questions in `eval/{set_name}.jsonl` "
           f"({sum(r['type'] != 'exclusion' for r in rows)} with a known deciding clause, "
           f"{sum(r['type'] == 'exclusion' for r in rows)} exclusion checks). No model is called.", "",
           "## Overall, by retrieval set-up", "",
           "| Set-up | Recall@1 | Recall@5 | Exclusion checks passed |", "|---|---|---|---|"]
    for name, _ in SETUPS:
        a, e = results[name]["by_type"]["all"], results[name]["exclusion"]
        r5_label = pct(a["r5"], a["n"]) + (" (in context)" if name in IN_CONTEXT else "")
        out.append(f"| {name} | {pct(a['r1'], a['n'])} | {r5_label} | {e['ok']} of {e['n']} |")
    out += ["", "## By source type (set-up `pipeline`, what the model sees)", "",
            "| Source type | Questions | Recall@1 | In context |", "|---|---|---|---|"]
    bt = results["pipeline"]["by_type"]
    for t in TYPES:
        if t in bt:
            out.append(f"| {t} | {bt[t]['n']} | {pct(bt[t]['r1'], bt[t]['n'])} | {pct(bt[t]['r5'], bt[t]['n'])} |")
    out += ["", "## Misses (set-up `pipeline`)", "", "| Question | Type | Deciding source | Top 3 retrieved |", "|---|---|---|---|"]
    for p in per_q:
        if ("in_context" in p and not p["in_context"]) or ("pass" in p and not p["pass"]):
            gold = ", ".join(p["gold"]) if "gold" in p else "(exclusion)"
            out.append(f"| {p['id']} | {p['type']} | {gold} | {'; '.join(p['top'])} |")
    md = "\n".join(out) + "\n"
    open(os.path.join(ROOT, "eval", out_name + ".md"), "w", encoding="utf-8").write(md)
    json.dump({"results": results, "per_question": per_q}, open(os.path.join(ROOT, "eval", out_name + ".json"), "w", encoding="utf-8"), indent=1)
    print(md)


if __name__ == "__main__":
    main()
