"""Date rules worked out in Python, with the limits read from the documents (models slip on date arithmetic).

- intimation(): was a claim intimated on time? Clause F1 of the governing wording, varied by a relief circular in
  force for the place, period and cause of the loss (manual 3.1, 16.1; SOP section 3).
- complaint_due(): by when must a complaint be resolved? The complaint date (a recorded call counts from the call
  date, manual 11.2) plus the resolution period in the Grievance Redressal Policy (R2).
"""
import re
from datetime import date, timedelta

import docs

DAY = r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def _d(s):
    return date.fromisoformat(s)


def intimation(c):
    gw = docs.governing_wording(c["start_date"])
    if not gw:
        return None
    version, wfile = gw
    f1 = docs.clause(wfile, "clause F1")
    m = re.search(r"within (\d+) (hours|days) of the loss", f1.text if f1 else "")
    if not m:
        return None
    limit_days = int(m.group(1)) / 24 if m.group(2) == "hours" else int(m.group(1))
    gap = (_d(c["intimation_date"]) - _d(c["loss_date"])).days
    sources = [f"{wfile}, clause F1", "database: claims"]
    basis = f"clause F1 of wording {version} allows {m.group(1)} {m.group(2)}"
    allowed = limit_days
    for ch in docs.CHUNKS:  # relief circulars in force (withdrawn or lapsed ones are already marked by the chain resolver)
        if ch.doc_type != "circular" or ch.status != "in_force":
            continue
        r = re.search(r"intimated within (\d+) days of the loss is treated as intimated on time", ch.text)
        w = re.search(r"between (\d{1,2} \w+ \d{4}) and (\d{1,2} \w+ \d{4}) in ([^.]+)\.", ch.text)
        if not (r and w):
            continue
        cities = [x.strip() for x in re.split(r",| and ", w.group(3)) if x.strip()]
        start, end = docs.iso(w.group(1)), docs.iso(w.group(2))
        weather = re.search(r"rainfall|flood", ch.text, re.I)
        if c["loss_city"] in cities and start <= c["loss_date"] <= end and (not weather or c["cause"].startswith("flood")):
            allowed = max(allowed, int(r.group(1)))
            basis = f"relief circular {ch.version} allows {r.group(1)} days for {c['cause'].replace('_', ' ')} losses in " \
                    f"{c['loss_city']} between {start} and {end}, instead of the {m.group(1)} {m.group(2)} in clause F1"
            sources.insert(0, ch.cite)
    on_time = gap <= allowed
    text = (f"{'Yes' if on_time else 'No'}: claim {c['claim_no']} was intimated {gap} days after the loss "
            f"({c['loss_date']} to {c['intimation_date']}), and {basis}."
            + ("" if on_time else " A late intimation is referred to a Claims Manager, not rejected by the desk (SOP section 3)."))
    return {"answer": text, "value": "yes" if on_time else "no", "sources": sources}


def _call_date(text, year_hint):
    m = re.search(DAY + r",?\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + MONTHS + r")(?:\s+(\d{4}))?", text, re.I)
    if m:
        return docs.iso(f"{m.group(2)} {m.group(3)} {m.group(4) or year_hint}")
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + MONTHS + r")\s+(\d{4})", text, re.I)
    return docs.iso(f"{m.group(1)} {m.group(2)} {m.group(3)}") if m else None


def complaint_due(c, today):
    calls = [ch for ch in docs.CHUNKS if c["claim_no"] in ch.text and ch.doc_type in ("helpline_recordings",)
             and re.search(r"complain", ch.text, re.I)]
    policy = next((ch for ch in docs.CHUNKS if ch.doc_type == "grievance_policy"), None)
    days = re.search(r"resolves it within (\d+) days", policy.text if policy else "")
    if not calls or not days:
        return None
    call = calls[0]
    when = _call_date(call.text, today[:4])
    if not when:
        return None
    due = _d(when) + timedelta(days=int(days.group(1)))
    due_text = f"{due.day} {due.strftime('%B %Y')}"
    pol = f"{policy.file}, clause R2"
    return {"answer": f"{due_text}: the complaint was made on the recorded helpline call of {_d(when).day} "
                      f"{_d(when).strftime('%B %Y')}, which counts as the date it was raised (Motor Claims Manual 11.2), "
                      f"and the Grievance Redressal Policy requires resolution within {days.group(1)} days (R2).",
            "value": due_text, "sources": [call.cite, pol, "16_Motor_Claims_Manual_2026.pdf, section 11.2"]}
