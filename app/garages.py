"""Garage cashless status on any date, and labour rates.

Manual 12.1: whether a garage is cashless on a date is decided by the network garage register as changed by the
bulletins up to that date. The register (07_...xlsx) is a snapshot; bulletins add, suspend and reinstate garages,
and one bulletin corrects an earlier one. This module turns them into a per-garage timeline of events.
"""
import glob
import os
import re

import db
import docs
from config import DOCS_DIR, TODAY

EVENT = re.compile(r"From (\d{1,2} \w+ \d{4}), garage (G-\d+)\s+([^.]*?)\s+(is suspended|is back in|has joined|returned to|joins|is removed|is reinstated)", re.I)
CORRECTION = re.compile(r"Correction[^:]*:\s*garage (G-\d+)[^.]*?(?:returned to|back in|suspended)[^.]*?from (\d{1,2} \w+ \d{4}), not (\d{1,2} \w+ \d{4})", re.I)


def _register():
    reg, snap_date, src = {}, None, None
    for path in glob.glob(os.path.join(DOCS_DIR, "*Network_Garages*.xlsx")):
        rows = docs.read_xlsx(path)
        src = os.path.basename(path)
        snap_date = docs.iso(src.replace("_", " ")) or "2026-11-01"
        for sheet in rows.values():
            for r in sheet["rows"]:
                if r and isinstance(r[0], str) and re.fullmatch(r"G-\d+", r[0].strip()):
                    reg[r[0].strip()] = {"name": r[1], "city": r[2], "cashless": str(r[3]).strip().lower() in ("yes", "y", "true", "1")}
    return reg, snap_date, src


def _events():
    events, corrections = [], []
    for path in sorted(glob.glob(os.path.join(DOCS_DIR, "11_Weekly_Bulletins", "*.md"))):
        name = os.path.basename(path)
        for line in docs.read_text(path).splitlines():
            c = CORRECTION.search(line)
            if c:
                corrections.append((c.group(1), docs.iso(c.group(3)), docs.iso(c.group(2)), name))
                continue
            m = EVENT.search(line)
            if m:
                on = not re.search(r"suspended|removed", m.group(4), re.I)
                events.append({"garage": m.group(2), "date": docs.iso(m.group(1)), "cashless": on, "source": name, "text": line.strip("- ").strip()})
    for gid, wrong, right, name in corrections:
        for e in events:
            if e["garage"] == gid and e["date"] == wrong:
                e["date"], e["source"] = right, f"{e['source']} as corrected by {name}"
    return sorted(events, key=lambda e: e["date"])


REGISTER, SNAP_DATE, REG_SRC = _register()
EVENTS = _events()


def status_on(gid, on_date):
    """(cashless?, explanation, sources) for one garage on one date."""
    evs = [e for e in EVENTS if e["garage"] == gid]
    reg = REGISTER.get(gid)
    g = db.garage(gid)
    label = f"{gid} {reg['name'] if reg else (g['name'] if g else '')}".strip()
    if on_date >= (SNAP_DATE or "0"):
        state = reg["cashless"] if reg else False
        why, srcs = f"the register of {SNAP_DATE} lists {label} as {'cashless' if state else 'not cashless'}", [REG_SRC]
        for e in evs:
            if SNAP_DATE < e["date"] <= on_date:
                state, why = e["cashless"], f"{e['text']}"
                srcs.insert(0, e["source"].split(" as corrected")[0])
        return state, why, srcs, label
    past = [e for e in evs if e["date"] <= on_date]
    if past:
        e = past[-1]
        return e["cashless"], e["text"], [e["source"].split(" as corrected")[0]], label
    if evs:  # before the first reported change, the garage was in the opposite state
        e = evs[0]
        return (not e["cashless"]), f"before {e['date']} ({e['text']})", [e["source"]], label
    state = reg["cashless"] if reg else False
    return state, f"the register of {SNAP_DATE} lists {label} as {'cashless' if state else 'not cashless'}", [REG_SRC], label


def answer(q, gid):
    from router import reply
    on = docs.iso(q) or TODAY
    if not REGISTER.get(gid) and not db.garage(gid) and not any(e["garage"] == gid for e in EVENTS):
        return reply(f"I can't find garage {gid} in LaneSure's garage records.", "not_found", ["database: garages"])
    state, why, srcs, label = status_on(gid, on)
    when = "today" if on == TODAY else f"on {on}"
    text = (f"{'Yes' if state else 'No'}: garage {label} is {'in' if state else 'not in'} the cashless network {when}. "
            f"Basis: {why}. Cashless status is the register as changed by the bulletins up to that date (Motor Claims Manual 12.1).")
    return reply(text, "yes" if state else "no", srcs + ["16_Motor_Claims_Manual_2026.pdf, section 12.1"])


def labour_rates():
    """Rates_2026 base rates and the (hidden) Multipliers sheet; formulas are evaluated here because the file has no cached values."""
    path = (glob.glob(os.path.join(DOCS_DIR, "*Labour_Rate_Card*.xlsx")) or [None])[0]
    if not path:
        return {}, {}, None
    sheets = docs.read_xlsx(path)
    current = next((k for k in sheets if "superseded" not in k.lower() and re.search(r"rates", k, re.I)), None)
    base = {str(r[0]).lower(): (r[1], r[2]) for r in sheets.get(current, {"rows": []})["rows"][1:] if r and r[0]}
    mult = {}
    for r in sheets.get("Multipliers", {"rows": []})["rows"][1:]:
        m = re.search(r"(\d)", str(r[0]))
        if m and isinstance(r[1], (int, float)):
            mult[int(m.group(1))] = r[1]
    return base, mult, (os.path.basename(path), current)


def labour_answer(q, gid):
    from router import reply
    g = db.garage(gid)
    base, mult, src = labour_rates()
    if not g or not base:
        return reply(f"I can't find garage {gid} or the labour rate card.", "not_found", ["database: garages"])
    op = next((k for k in base if k.split()[0][:5] in q.lower()), None)
    if not op:
        return reply("Which operation do you mean? The rate card covers: " + ", ".join(base) + ".", None, [f"{src[0]}, sheet {src[1]}"])
    unit, rate = base[op]
    m = mult.get(g["city_tier"], 1)
    amount = round(rate * m)
    return reply(f"₹{amount:,} {unit} for {op} at {gid} {g['name']}: the 2026 base rate ₹{rate:,} × the tier {g['city_tier']} "
                 f"multiplier {m} for {g['city']} (Labour Rate Card 2026; manual 12.2).", amount,
                 [f"{src[0]}, sheet {src[1]}", f"{src[0]}, sheet Multipliers", "database: garages", "16_Motor_Claims_Manual_2026.pdf, section 12.2"])
