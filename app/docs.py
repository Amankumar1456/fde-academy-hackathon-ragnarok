"""Ingest every document into clause-level chunks with metadata, and retrieve them with BM25 plus metadata rules.

Each chunk carries: file, locator (the clause, section, schedule, annexure, sheet or item that a citation names),
doc_type, title, version, effective_from, status, region and authority. Retrieval drops chunks that cannot decide
an answer (drafts, archive copies, other insurers' papers, superseded sheets, proposed tracked changes) unless the
question is about them, and ranks the governing wording first when the question names a policy or a date.
"""
import csv
import glob
import io
import json
import os
import re
import zipfile
from dataclasses import dataclass, field

from rank_bm25 import BM25Okapi

from config import DOCS_DIR, HERE

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
DATE_RE = re.compile(r"(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})", re.I)
FOOTER = re.compile(r"^(LaneSure General Insurance Limited (Policy wording|Add-on wording|Guideline|Motor Claims|Grievance).*|"
                    r"Fictional document created.*|.*not a real company\.?|Insurance is not a real company\.?|General Insurance is not a real company\.?)$")


def iso(text):
    m = DATE_RE.search(text or "")
    return f"{int(m.group(3)):04d}-{MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}" if m else None


@dataclass
class Chunk:
    file: str
    locator: str
    text: str
    doc_type: str = "other"
    title: str = ""
    version: str = ""
    effective_from: str = ""
    status: str = "in_force"   # in_force, superseded, proposed, withdrawn, draft, archived, other_insurer, restricted, unreadable
    region: str = ""
    authority: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def cite(self):
        return f"{self.file}, {self.locator}" if self.locator else self.file


# ---------- what kind of document is this (decided from the file name, its folder and its first lines) ----------

def classify(path, head):
    name, rel = os.path.basename(path), os.path.relpath(path, DOCS_DIR).replace("\\", "/")
    meta = {"doc_type": "other", "status": "in_force", "authority": "LaneSure"}
    if rel.startswith("_archive/") or "DRAFT" in name.upper():
        meta["status"] = "archived" if rel.startswith("_archive/") else "draft"
    if rel.startswith("21_Other_Insurers/"):
        meta.update(doc_type="other_insurer", status="other_insurer", authority=name.split("_")[0])
    elif "Policy_Wording" in name:
        meta["doc_type"] = "wording"
        v = re.search(r"Version (\d+)", head)
        meta["version"] = f"v{v.group(1)}" if v else ""
        m = re.search(r"Effective ([^\n]+)", head)
        meta["effective_from"] = iso(m.group(1)) if m else ""
    elif "Addon_Covers" in name:
        meta.update(doc_type="addon_wording", effective_from=iso(head) or "")
    elif "Claims_Desk_SOP" in name:
        meta["doc_type"] = "sop"
        if "under_review" in name:
            meta["status"] = "proposed"
    elif "Motor_Claims_Manual" in name:
        meta["doc_type"] = "manual"
    elif "Surveyor_Guidelines" in name:
        meta["doc_type"] = "guideline"
    elif rel.startswith("10_Circulars/"):
        meta["doc_type"] = "circular"
        n = re.search(r"LS[-/]CL[-/](\d{4})[-/](\d+)", name)
        meta["version"] = f"LS/CL/{n.group(1)}/{n.group(2)}" if n else ""
        d = re.search(r"Date:\s*([^\n]+)", head)
        meta["effective_from"] = iso(d.group(1)) if d else ""
        if re.search(r"Region West-3|Re[gq][i1l]on West-3|Pune, Kolhapur", head):
            meta["region"] = "West-3"
    elif rel.startswith("11_Weekly_Bulletins/"):
        meta.update(doc_type="bulletin", effective_from=re.search(r"\d{4}-\d{2}-\d{2}", name).group(0))
    elif rel.startswith("29_Regional_Memos/"):
        meta["doc_type"] = "regional_memo"
        r = re.search(r"Memo_([A-Z]+)-(\d)", name)
        meta["region"] = {"NR": "North-", "WR": "West-"}.get(r.group(1), r.group(1)) + r.group(2) if r else ""
    elif "Rate_Card_Addendum" in name:
        meta.update(doc_type="rate_addendum", effective_from="2027-01-01" if "2027" in name else iso(head) or "")
    elif "SIU" in name:
        meta.update(doc_type="siu", status="restricted")
    elif "FAQ" in name:
        meta["doc_type"] = "faq"
    elif "Brochure" in name:
        meta["doc_type"] = "brochure"
    elif "Grievance_Redressal" in name:
        meta["doc_type"] = "grievance_policy"
    elif "Network_Garages" in name:
        meta.update(doc_type="garage_register", effective_from=iso(name.replace("_", " ")) or "2026-11-01")
    elif "Labour_Rate_Card" in name:
        meta["doc_type"] = "labour_rates"
    elif "Rate_Tables" in name:
        meta["doc_type"] = "rate_tables"
    else:
        meta["doc_type"] = re.sub(r"^\d+_", "", rel.split("/")[0]).lower()
    meta["title"] = (head.strip().splitlines() or [name])[0][:120]
    return meta


# ---------- readers, one per file type ----------

def issued_passwords():
    """Passwords are issued by the IT service desk (manual 10.4): the quoted strings in its export's resolutions."""
    out = []
    for p in glob.glob(os.path.join(DOCS_DIR, "*IT_Service_Desk*.csv")):
        out += re.findall(r"[“\"']([^“”\"'\s]{6,40})[”\"']", read_text(p))
    return out


def read_pdf(path):
    """Text pages of a PDF. A protected file is opened in memory with an issued password; its text is never
    written to disk, and its chunks stay restricted to Claims Managers (manual 10.3)."""
    from pypdf import PdfReader
    r = PdfReader(path)
    if r.is_encrypted:
        if not any(r.decrypt(pw) for pw in issued_passwords()):
            raise PermissionError("protected, no issued password opens it")
    return [(p.extract_text() or "") for p in r.pages]


def clean_lines(text):
    return [l for l in text.splitlines() if l.strip() and not FOOTER.match(l.strip()) and not re.match(r"^--- page \d+$", l)]


def read_docx_issued(path):
    """Text of a Word file as issued: tracked insertions are dropped and tracked deletions kept (manual 2.4).
    Proposed text is returned separately so the assistant can say a change is only proposed."""
    x = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    proposed = re.findall(r"<w:ins [^>]*>(.*?)</w:ins>", x, re.S)
    issued = re.sub(r"<w:ins [^>]*>.*?</w:ins>", "", x, flags=re.S).replace("<w:delText", "<w:t").replace("</w:delText>", "</w:t>")
    out = re.sub(r"<[^>]+>", "", issued.replace("</w:p>", "\n"))
    prop = [re.sub(r"<[^>]+>", "", p) for p in proposed]
    return out, prop


def read_xlsx(path):
    """Each sheet as rows of cached values (formulas come back as the numbers Excel last computed)."""
    import openpyxl
    out = {}
    wb_v = openpyxl.load_workbook(path, data_only=True)
    wb_f = openpyxl.load_workbook(path, data_only=False)
    for ws in wb_v.worksheets:
        rows = []
        for r_v, r_f in zip(ws.iter_rows(), wb_f[ws.title].iter_rows()):
            vals = []
            for cv, cf in zip(r_v, r_f):
                v = cv.value
                if v is None and isinstance(cf.value, str) and cf.value.startswith("="):
                    v = cf.value  # no cached value: keep the formula so it can be evaluated
                vals.append(v)
            if any(v is not None for v in vals):
                rows.append(vals)
        out[ws.title] = {"rows": rows, "hidden": ws.sheet_state != "visible"}
    return out


def read_text(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


MEDIA_CACHE = os.path.join(HERE, "media_cache")


def normalise_ids(text):
    """Speech-to-text and OCR run claim and policy numbers together ("CL260003158"); restore the record format."""
    text = re.sub(r"\bCL[-\s]?(\d{2})[-\s]?(\d{7})\b", r"CL-\1-\2", text, flags=re.I)
    text = re.sub(r"\bLS[-\s]?PC[-\s]?(\d{2})[-\s]?(\d{6})\b", r"LS-PC-\1-\2", text, flags=re.I)
    return re.sub(r"\bG[-\s]?(\d{3})\b", r"G-\1", text, flags=re.I) if re.search(r"\bgarage\b|\bG[-\s]\d{3}\b", text, re.I) else text


def redact_secrets(text):
    """Passwords issued in the IT service desk export must never reach an answer (manual 10.4)."""
    return re.sub(r"([Pp]assword[^“\"']{0,60}[“\"'])[^“”\"']+([”\"'])", r"\1[redacted]\2", text)


def media_text(path):
    """Text taken once from a scan, photo, screenshot or recording (see app/extract_media.py), keyed by file hash."""
    import hashlib
    h = hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]
    p = os.path.join(MEDIA_CACHE, h + ".json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    return None


# ---------- chunkers ----------

CLAUSE = re.compile(r"^([A-Z]\d{1,2}[A-Z]?|S\d+)\s+(?=[A-Z(])")
SECTION = re.compile(r"^(\d{1,2}\.\d{1,2})\s+")
HEADING = re.compile(r"^(Part [A-Z]\.[^\n]*|Schedule [A-Z]:[^\n]*|Annexure [A-Z]:[^\n]*|\d{1,2}\. [A-Z][^\n]{2,60}|"
                     r"[A-Z][\w ,-]{3,60} \(code [A-Z]+\))$")


def chunk_structured(lines, meta, file):
    """Split wording, add-on, guideline and manual text at clause, section, schedule and annexure starts."""
    chunks, cur_loc, cur, context = [], "header", [], ""

    def flush():
        if cur and "".join(cur).strip():
            body = re.sub(r"\bE-\s+(\d)", r"E-\1", " ".join(cur))  # endorsement numbers wrap in the PDF table ("E-\n07")
            chunks.append(Chunk(file, cur_loc, (context + ": " if context else "") + body, **meta))

    for line in lines:
        s = line.strip()
        h = HEADING.match(s)
        in_annex = cur_loc.startswith(("Annexure", "Schedule"))  # table rows can start with "4.9" or "C4": not new clauses
        c = CLAUSE.match(s) if meta["doc_type"] != "manual" and not in_annex else None
        sec = SECTION.match(s) if meta["doc_type"] == "manual" and not in_annex else None
        if h and (s.startswith(("Schedule", "Annexure")) or not (c or sec)):
            flush()
            label = s.split(":")[0].strip()
            if s.startswith(("Schedule", "Annexure")):
                cur_loc, cur, context = label, [s], ""
            else:
                cur_loc, cur, context = (f"section {label.split('.')[0]}" if re.match(r"\d", label) else cur_loc), [], s
                if meta["doc_type"] == "manual" and re.match(r"\d", label):
                    cur_loc = f"section {label.split('.')[0]}"
            continue
        if c or sec:
            flush()
            loc = (c or sec).group(1)
            cur_loc = f"clause {loc}" if c else f"section {loc}"
            cur = [s]
            continue
        cur.append(s)
    flush()
    return chunks


def chunk_sop(text, meta, file):
    chunks, loc, cur = [], "header", []
    for line in (l.strip() for l in text.splitlines()):
        if not line or FOOTER.match(line):
            continue
        m = re.match(r"^(\d{1,2})\.\s+\S", line)
        if m:
            if cur:
                chunks.append(Chunk(file, loc, " ".join(cur), **meta))
            loc, cur = f"section {m.group(1)}", [line]
        else:
            cur.append(line)
    if cur:
        chunks.append(Chunk(file, loc, " ".join(cur), **meta))
    return chunks


def window(text, size=900):
    paras, out, cur = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()], [], ""
    for p in paras:
        if len(cur) + len(p) > size and cur:
            out.append(cur)
            cur = ""
        cur += ("\n" if cur else "") + p
    if cur:
        out.append(cur)
    return out


def load_file(path):
    name, ext = os.path.basename(path), os.path.splitext(path)[1].lower()
    chunks = []
    if ext == ".pdf":
        cached = media_text(path)  # a vision transcription of the page beats a scan's own OCR layer
        err = "no text layer"
        if cached:
            text = normalise_ids(cached.get("text", ""))
            pages = [p for p in re.split(r"--- page \d+\n?", text) if p.strip()] or [text]
        else:
            try:
                pages = read_pdf(path)
            except Exception as e:
                pages, err = None, type(e).__name__
            text = "\n".join(pages or [])
        unreadable = (re.search(r"\[UNREADABLE (?:PAGE|FILE)|\[illegible\]", text or "", re.I)
                      or len((text or "").strip()) < 40)
        if unreadable and len(re.sub(r"\[[^\]]*\]", "", text or "").strip()) < 200:
            meta = classify(path, name)
            meta["status"] = "restricted" if meta["doc_type"] == "siu" else "unreadable"
            what = text.strip() if text and text.strip() else f"({err})"
            return [Chunk(name, "whole file", f"{name} cannot be read: {what[:300]}. The desk records it as unreadable "
                          "and asks the sender for a fresh copy (Motor Claims Manual 2.8).", **meta)]
        meta = classify(path, "\n".join(clean_lines(text)[:8]))
        lines = clean_lines(text)
        if meta["doc_type"] in ("wording", "addon_wording", "manual", "guideline"):
            chunks = chunk_structured(lines, meta, name)
        elif meta["doc_type"] == "circular":
            chunks = [Chunk(name, f"circular {meta.get('version') or name}", " ".join(lines), **meta)]
        else:
            for i, page in enumerate(pages or [text], 1):
                for j, w in enumerate(window("\n".join(clean_lines(page)))):
                    chunks.append(Chunk(name, f"page {i}", w, **meta))
    elif ext == ".md":
        text = read_text(path)
        meta = classify(path, text[:400])
        if meta["doc_type"] == "bulletin":
            for i, item in enumerate(re.findall(r"^\s*[-*]\s+(.+)$", text, re.M), 1):
                chunks.append(Chunk(name, f"item {i}", f"Bulletin week of {meta['effective_from']}: {item}", **meta))
        else:
            parts = re.split(r"\n(?=\*\*|#{1,3} )", text)
            for i, part in enumerate(p for p in parts if p.strip()):
                head = re.match(r"\s*(?:\*\*(.+?)\*\*|#{1,3} (.+))", part)
                loc = (head.group(1) or head.group(2)).strip()[:60] if head else f"para {i + 1}"
                for w in window(part):
                    chunks.append(Chunk(name, loc, w, **meta))
    elif ext == ".docx":
        issued, proposed = read_docx_issued(path)
        meta = classify(path, issued[:300])
        chunks = chunk_sop(issued, meta, name)
        for p in proposed:
            m2 = dict(meta, status="proposed")
            chunks.append(Chunk(name, "tracked change (not accepted)", f"Proposed tracked change, not in force: {p}", **m2))
    elif ext == ".xlsx":
        meta = classify(path, name)
        for sheet, data in read_xlsx(path).items():
            m2 = dict(meta)
            if "superseded" in sheet.lower():
                m2["status"] = "superseded"
            rows = data["rows"]
            header, body = rows[0] if rows else [], rows[1:]
            for k in range(0, max(len(body), 1), 25):
                lines = [" | ".join("" if v is None else str(v) for v in header)]
                lines += [" | ".join("" if v is None else str(v) for v in r) for r in body[k:k + 25]]
                chunks.append(Chunk(name, f"sheet {sheet}", f"{name} sheet {sheet}" + (" (hidden)" if data["hidden"] else "")
                                    + ":\n" + "\n".join(lines), **m2))
    elif ext == ".csv":
        text = redact_secrets(read_text(path))
        meta = classify(path, text[:200])
        first = text.splitlines()[0] if text else ""
        dialect = "excel"
        if first.count(";") > first.count(","):
            csv.register_dialect("semicolon", delimiter=";")
            dialect = "semicolon"
        rows = list(csv.reader(io.StringIO(text), dialect))
        header = rows[0] if rows else []
        for i, r in enumerate(rows[1:], 2):
            chunks.append(Chunk(name, f"row {i}", "; ".join(f"{h}: {v}" for h, v in zip(header, r)), **meta))
    elif ext in (".jpg", ".jpeg", ".png", ".wav", ".mp3", ".m4a"):
        meta = classify(path, name)
        cached = media_text(path)
        if cached and cached.get("text", "").strip():
            loc = cached.get("locator", "transcript" if ext in (".wav", ".mp3", ".m4a") else "image text")
            for w in window(normalise_ids(cached["text"]), 1200):
                chunks.append(Chunk(name, loc, w, **meta))
        else:
            meta["status"] = "unreadable"
            chunks.append(Chunk(name, "whole file", f"{name}: no text has been extracted from this file.", **meta))
    return chunks


def load_all():
    out = []
    for path in sorted(glob.glob(os.path.join(DOCS_DIR, "**", "*"), recursive=True)):
        if os.path.isdir(path) or os.path.basename(path).lower() == "readme.md":
            continue
        try:
            out.extend(load_file(path))
        except Exception as e:  # one bad file must not stop the service
            print(f"ingest skipped {os.path.basename(path)}: {type(e).__name__}: {e}")
    return [c for c in out if c.text.strip()]


# ---------- retrieval ----------

STOP = set("a an the of to in on for and or is are be was were what which who whom how much many does do did can could "
           "will would should my our your their its it this that there with by at from as under than then any".split())
_GLOSSARY = json.load(open(os.path.join(HERE, "glossary.json"), encoding="utf-8"))["terms"]
SYN = {k: v for k, v in _GLOSSARY.items() if " " not in k}
PHRASES = {k: v for k, v in _GLOSSARY.items() if " " in k}


def tokens(text, expand=True):
    low = (text or "").lower()
    out = []
    if expand:
        for phrase, extra in PHRASES.items():
            if phrase in low:
                out.extend(extra)
    for t in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", low):
        if t in STOP:
            continue
        out.append(t[:-1] if len(t) > 4 and t.endswith("s") else t)
        if expand:
            out.extend(SYN.get(t, []))
    return out


def resolve_circular_chain(chunks, today=None):
    """Manual 2.3 and 16.4: read the whole chain. A circular that another circular withdraws (from a date on or before
    today) is marked withdrawn; one whose own text says it lapsed before today is marked lapsed; one that another
    replaces is marked superseded. The statements are read from the circulars themselves, so a new circular in the
    chain is handled without code changes. Marked circulars drop out of retrieval (EXCLUDED)."""
    from config import TODAY
    today = today or TODAY
    by_ref = {c.version: c for c in chunks if c.doc_type == "circular" and c.version}
    for c in chunks:
        if c.doc_type != "circular":
            continue
        for m in re.finditer(r"(?:circular )?LS/CL/(\d{4})/(\d+)[^.]{0,80}?is withdrawn(?: with effect)? from (\d{1,2} \w+ \d{4})", c.text, re.I):
            target, when = by_ref.get(f"LS/CL/{m.group(1)}/{m.group(2)}"), iso(m.group(3))
            if target and target is not c and when and when <= today:
                target.status = "withdrawn"
                target.extra.update(withdrawn_by=c.version, withdrawn_from=when)
                target.text = f"[WITHDRAWN from {when} by circular {c.version}] " + target.text
        for m in re.finditer(r"(?:circular )?LS/CL/(\d{4})/(\d+)[^.]{0,60}?is replaced by", c.text, re.I):
            target = by_ref.get(f"LS/CL/{m.group(1)}/{m.group(2)}")
            if target and target is not c and c.effective_from and c.effective_from <= today:
                target.status, target.extra["superseded_by"] = "superseded", c.version
        lapse = re.search(r"lapses on (\d{1,2} \w+ \d{4})", c.text, re.I)
        if lapse and iso(lapse.group(1)) and iso(lapse.group(1)) < today and c.status == "in_force":
            c.status = "lapsed"
            c.text = f"[LAPSED on {iso(lapse.group(1))}] " + c.text
    return chunks


CHUNKS = resolve_circular_chain(load_all())
_INDEX = BM25Okapi([tokens(f"{c.title} {c.locator} {c.text}", expand=False) for c in CHUNKS]) if CHUNKS else None
EXCLUDED = {"draft", "archived", "other_insurer", "superseded", "proposed", "withdrawn", "lapsed"}

# ---------- optional dense retrieval (EMBED=on): BGE-small through fastembed (ONNX, no torch) ----------
EMBED_MODEL = os.environ.get("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
EMB_DIR = os.path.join(HERE, "emb_cache")
DENSE_EXTRA = int(os.environ.get("DENSE_EXTRA", "1"))  # chunks the dense ranking may add after the BM25 top k
_emb = {"model": None, "matrix": None}


def _chunk_text(c):
    return f"{c.title} {c.locator} {c.text}"[:1500]


def embeddings_on():
    return os.environ.get("EMBED", "on").lower() not in ("0", "off", "false", "no")


def _load_embeddings():
    """Chunk vectors are computed once (python app/docs.py --embed) and cached by text hash in app/emb_cache/,
    so startup only embeds chunks it has not seen. Returns None when fastembed is not installed."""
    if _emb["matrix"] is not None or not embeddings_on():
        return _emb["matrix"]
    with _EMB_LOCK:  # the startup warm-up and a first question must not load the model twice
        if _emb["matrix"] is not None:
            return _emb["matrix"]
        return _load_embeddings_locked()


import threading as _threading  # noqa: E402

_EMB_LOCK = _threading.Lock()


def _load_embeddings_locked():
    if _emb.get("failed"):
        return None
    try:
        import hashlib
        import numpy as np
        from fastembed import TextEmbedding
        model = _emb["model"] = _emb["model"] or TextEmbedding(EMBED_MODEL, cache_dir=os.environ.get("EMBED_CACHE_DIR"))
    except Exception as e:  # no package, no model, no network: keyword retrieval carries on alone
        print(f"embeddings off: {type(e).__name__}: {str(e)[:120]}")
        _emb["failed"] = True
        return None
    path = os.path.join(EMB_DIR, EMBED_MODEL.replace("/", "_") + ".npz")
    cache = {}
    if os.path.exists(path):
        z = np.load(path)
        cache = dict(zip(z["keys"].tolist(), z["vecs"]))
    keys = [hashlib.sha256(_chunk_text(c).encode()).hexdigest()[:16] for c in CHUNKS]
    missing = [i for i, k in enumerate(keys) if k not in cache]
    if missing:
        for i, v in zip(missing, model.embed([_chunk_text(CHUNKS[i]) for i in missing], batch_size=32)):
            cache[keys[i]] = v
        try:
            os.makedirs(EMB_DIR, exist_ok=True)
            np.savez_compressed(path, keys=np.array(keys), vecs=np.array([cache[k] for k in keys], dtype=np.float32))
        except OSError:
            pass
    m = np.array([cache[k] for k in keys], dtype=np.float32)
    _emb["matrix"] = m / (np.linalg.norm(m, axis=1, keepdims=True) + 1e-9)
    return _emb["matrix"]


def dense_scores(query):
    m = _load_embeddings()
    if m is None:
        return None
    import numpy as np
    q = np.array(list(_emb["model"].query_embed([query]))[0], dtype=np.float32)
    return m @ (q / (np.linalg.norm(q) + 1e-9))


def search(query, k=8, role="claims_executive", include=(), wording=None, extra_terms=""):
    """BM25 over clause chunks, then metadata rules: drop excluded statuses, keep restricted SIU text for managers
    only, and boost the governing wording version when one is known."""
    if not _INDEX:
        return []
    scores = _INDEX.get_scores(tokens(query + " " + extra_terms))
    def allowed(c):
        if c.status in EXCLUDED and c.status not in include and c.doc_type not in include:
            return False
        return not (c.status == "restricted" and role != "claims_manager")

    ranked = []
    for i, c in enumerate(CHUNKS):
        s = scores[i]
        if s <= 0 or not allowed(c):
            continue
        if c.doc_type == "wording" and wording:
            s *= 1.6 if c.version == wording else 0.35
        if c.doc_type in ("faq", "brochure", "bulletin"):
            s *= 0.8  # these simplify or report; the wording and manual decide (manual 2.1, 2.9)
        ranked.append((s, i))
    ranked.sort(reverse=True)
    out = [CHUNKS[i] for _, i in ranked[:k]]
    # Dense rescue: the keyword ranking above is kept as it is; embeddings may only ADD up to DENSE_EXTRA chunks it
    # missed (a paraphrase with no shared words), under the same metadata rules. They never displace a BM25 hit.
    dense = dense_scores(query) if embeddings_on() and DENSE_EXTRA else None
    if dense is not None:
        taken = {id(c) for c in out}
        for i in sorted(range(len(CHUNKS)), key=lambda i: -dense[i]):
            c = CHUNKS[i]
            if len(out) >= k + DENSE_EXTRA:
                break
            if id(c) in taken or not allowed(c) or c.doc_type in ("bulletin", "faq", "brochure"):
                continue
            if c.doc_type == "wording" and wording and c.version != wording:
                continue
            out.append(c)
            taken.add(id(c))
    return out


XREF = re.compile(r"\b(Schedule [A-C]|Annexure [A-E]|(?:clause|clauses) ([A-Z]\d{1,2}[A-Z]?)|(?:section|sections|definition) (\d{1,2}\.\d{1,2})|"
                  r"(?:circular )?LS/CL/(\d{4})/(\d+)|endorsement)", re.I)


def _definitions():
    """Manual section 1 defines terms ("1.14  Metro City: ..."); a clause that uses a defined word applies that
    definition (manual section 1). Map each term to its definition chunk so retrieval can pull it in."""
    out = {}
    for c in CHUNKS:
        if c.doc_type == "manual" and re.match(r"section 1\.\d+$", c.locator):
            m = re.search(r"1\.\d+\s+([A-Z][\w\- ]{2,40}?):", c.text)
            if m and len(m.group(1).split()) >= 2:  # multi-word terms only ("Metro City", "Night-time loss")
                out[m.group(1)] = c
    return out


DEFINITIONS = _definitions()


def _addons():
    """Add-on name -> its clauses, read from the add-on wording's own headings ("Engine Protect add-on (code EP)")."""
    out = {}
    for c in CHUNKS:
        if c.doc_type == "addon_wording" and c.locator.startswith("clause"):
            m = re.match(r"([A-Z][\w ]+?) add-on \(code \w+\):", c.text)
            if m:
                out.setdefault(m.group(1).strip(), []).append(c)
    return out


ADDONS = _addons()


# ---------- exception links: rule A in one document, its exception or amendment in another ----------
# A circular, endorsement, addendum, manual or SOP passage that varies a rule often never names the rule's clause
# ("a claim intimated within 30 days ... whatever the wording's intimation clause says"). Ranking alone can leave it
# outside the top k. So at ingest each exception-like passage is linked to the base clauses it modifies, and at
# query time any retrieved base clause brings its linked exceptions with it; the precedence rules (latest valid
# circular, approved endorsements, governing wording) then decide which one wins.

EXCEPTION_CUE = re.compile(r"\b(except|exception|notwithstanding|instead of|in place of|replaces?|revised?|revises|"
                           r"amend\w*|overrides?|whatever the|treated as|lowers?|raises?|is withdrawn|varied by)\b", re.I)
EXCEPTION_TYPES = ("circular", "manual", "sop", "addon_wording", "rate_addendum", "regional_memo")
BASE_TYPES = ("wording", "addon_wording", "manual", "sop")
_REF = re.compile(r"\b(?:clause|clauses)\s+([A-Z]\d{1,2}[A-Z]?)\b|\bSOP section (\d{1,2})\b|\b(?:section|sections)\s+(\d{1,2}\.\d{1,2})\b|"
                  r"\b(Schedule [A-C])\b|\b(Annexure [A-E])\b")


def build_exception_links(chunks, min_ratio=0.85, top=2, min_score=8.0):
    """Return {id(base chunk): [exception chunks]}. Pure function of the chunk list, so it can be tested alone.
    Links come from explicit references where the exception names the clause, else from subject matching: BM25 of the
    exception's own words over the base clauses of other documents, keeping clauses within `min_ratio` of the best."""
    links = {}
    bases = [c for c in chunks if c.doc_type in BASE_TYPES and c.status not in EXCLUDED and c.locator not in ("header",)]
    if not bases:
        return links
    index = BM25Okapi([tokens(f"{c.title} {c.locator} {c.text}", expand=False) for c in bases])
    for ex in chunks:
        if ex.doc_type not in EXCEPTION_TYPES or ex.status in EXCLUDED or not EXCEPTION_CUE.search(ex.text):
            continue
        if (ex.doc_type == "manual" and ex.locator.startswith("section 1.")) or ex.locator in ("header", "whole file"):
            continue  # definitions are linked separately (DEFINITIONS); title pages state no rule
        targets = []
        for m in _REF.finditer(ex.text):
            clause, sop, sec, sched, annex = m.groups()
            if clause:
                targets += [b for b in bases if b.locator == f"clause {clause}" and b.file != ex.file]
            elif sop:
                targets += [b for b in bases if b.doc_type == "sop" and b.locator == f"section {sop}"]
            elif sec:
                targets += [b for b in bases if b.doc_type == "manual" and b.locator == f"section {sec}" and b.file != ex.file]
            elif sched:
                targets += [b for b in bases if b.locator == sched and b.doc_type == "wording"]
        if not targets:  # no clause named: match each exception sentence (with the one before it) on its subject
            sents = [s for s in re.split(r"(?<=[.;])\s+", ex.text) if s.strip()]
            others = [i for i, b in enumerate(bases) if b.file != ex.file]  # an exception varies another document
            for k, s in enumerate(sents):
                if not EXCEPTION_CUE.search(s):
                    continue
                subject = " ".join(sents[max(0, k - 1):k + 1])
                subject = re.sub(r"\d{1,2} \w+ \d{4}|Circular LS/CL/\S+|Date:[^.]*|To:[^.]*", " ", subject)
                scores = index.get_scores(tokens(subject, expand=False))
                order = sorted(others, key=lambda i: -scores[i])
                if not order or scores[order[0]] < min_score:
                    continue  # too weak a match to claim a link
                best, groups = scores[order[0]], []
                for i in order:
                    if scores[i] < min_ratio * best:
                        break
                    key = (bases[i].doc_type, bases[i].locator)  # one clause across wording versions is one group
                    if key not in groups:
                        if len(groups) == top:
                            break
                        groups.append(key)
                    targets.append(bases[i])
        for b in targets:
            lst = links.setdefault(id(b), [])
            if ex not in lst:
                lst.append(ex)
    return links


EXCEPTION_LINKS = build_exception_links(CHUNKS)


def expand(hits, wording=None, role="claims_executive", limit=6):
    """Follow cross-references from the top hits: Schedule and clause references to the governing wording, manual
    sections, Annexure C when an endorsement or dagger note is mentioned, cited circulars, and defined terms."""
    want, seen = [], {id(h) for h in hits}
    for h in hits:  # exceptions and amendments linked at ingest come first: they can change the answer
        want.extend(EXCEPTION_LINKS.get(id(h), []))
    for h in hits:
        same_file = h.file
        for m in XREF.finditer(h.text):
            ref = m.group(1)
            if ref.lower().startswith("schedule") or (m.group(2) and h.doc_type in ("addon_wording", "manual", "sop")):
                target = [c for c in CHUNKS if c.doc_type == "wording" and c.status == "in_force"
                          and c.locator == (ref if ref.lower().startswith("schedule") else f"clause {m.group(2)}")
                          and (not wording or c.version == wording)]
            elif m.group(2):
                target = [c for c in CHUNKS if c.file == same_file and c.locator == f"clause {m.group(2)}"]
            elif m.group(3):
                target = [c for c in CHUNKS if c.doc_type == "manual" and c.locator == f"section {m.group(3)}"]
            elif ref.lower().startswith("annexure") or ref.lower() == "endorsement":
                label = ref if ref.lower().startswith("annexure") else "Annexure C"
                target = [c for c in CHUNKS if c.doc_type == "manual" and c.locator == label.title().replace("Annexure", "Annexure")]
            elif m.group(4):
                target = [c for c in CHUNKS if c.doc_type == "circular" and c.version == f"LS/CL/{m.group(4)}/{m.group(5)}"]
            else:
                target = []
            want.extend(target[:1])
        if "†" in h.text:
            want.extend(c for c in CHUNKS if c.doc_type == "manual" and c.locator == "Annexure C")
        if h.doc_type in ("manual", "sop", "faq", "brochure", "bulletin"):
            # Manual 2.1: for an add-on, the add-on wording governs. When a secondary document talks about an
            # add-on, bring that add-on's own clauses so the model can check one against the other.
            for name, clauses in ADDONS.items():
                if name.lower() in h.text.lower():
                    want.extend(clauses[:3])
        for term, c in DEFINITIONS.items():
            if term in h.text and h is not c and not h.locator.startswith("section 1."):
                want.append(c)
    out = []
    for c in want:
        if id(c) not in seen and not (c.status == "restricted" and role != "claims_manager"):
            seen.add(id(c))
            out.append(c)
    return out[:limit]


def wordings():
    """Wording versions with the date each takes effect, read from the documents themselves."""
    seen = {}
    for c in CHUNKS:
        if c.doc_type == "wording" and c.status == "in_force" and c.version and c.effective_from:
            seen[c.version] = (c.effective_from, c.file)
    return sorted(seen.items(), key=lambda kv: kv[1][0])


def governing_wording(start_date):
    """Clause A2: the wording in force on the policy's start date governs it until it expires."""
    chosen = None
    for version, (eff, file) in wordings():
        if start_date and start_date >= eff:
            chosen = (version, file)
    return chosen


def clause(file_part, locator):
    for c in CHUNKS:
        if file_part in c.file and c.locator == locator:
            return c
    return None
