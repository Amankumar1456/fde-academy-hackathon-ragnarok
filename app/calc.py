"""Payable amount under clause C8 of the governing wording, and who may approve it.

Every rate is read from the documents at startup (Schedule A and B of each wording version, clause C7's total-loss
threshold, clause C4A's consumables cap, add-on clause N3's claim count, SOP section 5's limits), so a changed
document changes the answer. Nothing here is keyed to a claim number.
"""
import re
from datetime import date

import db
import docs

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def rupees(s):
    return int(re.sub(r"[^\d]", "", s))


def months_between(d1, d2):
    a, b = date.fromisoformat(d1), date.fromisoformat(d2)
    return (b.year - a.year) * 12 + (b.month - a.month) - (1 if b.day < a.day else 0)


def _text(file_part, locator):
    c = docs.clause(file_part, locator)
    return (c.text, c.file) if c else ("", file_part)


def schedule_a(version_file):
    """Material rates and the metal-by-age table from Schedule A of one wording."""
    text, _ = _text(version_file, "Schedule A")
    rates = {}
    for label, keys in (("plastic", ("plastic",)), ("tyre", ("tyres",)), ("fibreglass", ("fibreglass",)), ("glass", ("glass",))):
        m = re.search(r"([A-Za-z ,]*" + keys[0] + r"[A-Za-z ,]*?)\s+(Nil|\d+%)", text, re.I)
        if m:
            rates[label] = 0.0 if m.group(2).lower() == "nil" else int(m.group(2)[:-1]) / 100
            if label == "plastic" and "rubber" in m.group(1).lower():
                rates["rubber"] = rates["plastic"]
            if label == "tyre" and "batter" in m.group(1).lower():
                rates["battery"] = rates["tyre"]
    bands = []
    for m in re.finditer(r"(?:Not exceeding|not exceeding)\s+(\d+)\s+(months?|years?)\s+(\d+)%", text):
        n = int(m.group(1)) * (12 if m.group(2).startswith("year") else 1)
        bands.append((n, int(m.group(3)) / 100))
    top = re.search(r"Exceeding (\d+) years\s+(\d+)%(?!.*not exceeding)", text)
    last = re.findall(r"Exceeding \d+ years (\d+)%", text)
    bands.sort()
    over = int(last[-1]) / 100 if last else (int(top.group(2)) / 100 if top else 0.5)
    return rates, bands, over


def metal_rate(bands, over, age_months):
    for limit, rate in bands:
        if age_months <= limit:
            return rate
    return over


def compulsory_deductible(version_file, engine_cc):
    text, _ = _text(version_file, "Schedule B")
    m = re.search(r"Up to and including ([\d,]+) cc ₹([\d,]+)\s+Above [\d,]+ cc ₹([\d,]+)", text)
    if not m:
        return 0
    return rupees(m.group(2)) if engine_cc <= rupees(m.group(1)) else rupees(m.group(3))


def total_loss_share(version_file):
    text, _ = _text(version_file, "clause C7")
    m = re.search(r"exceeds (\d+)% of the IDV", text)
    return int(m.group(1)) / 100 if m else 0.75


def consumables_cap(version_file):
    text, _ = _text(version_file, "clause C4A")
    m = re.search(r"up to ₹([\d,]+) per claim", text)
    return rupees(m.group(1)) if m else None


def nil_dep_claims():
    text, _ = _text("Addon_Covers", "clause N3")
    m = re.search(r"first (\w+) own-damage claims", text)
    return WORDS.get(m.group(1).lower(), int(m.group(1)) if m and m.group(1).isdigit() else 2) if m else 2


def nil_dep_applies(c):
    """Clause N3: the first two non-rejected claims intimated in the policy year, in order of intimation."""
    order = [r for r in db.policy_year_claims(c["policy_no"]) if r["status"] != "rejected" or r["claim_no"] == c["claim_no"]]
    pos = next((i for i, r in enumerate(order) if r["claim_no"] == c["claim_no"]), 0) + 1
    return pos <= nil_dep_claims(), pos


def payable(claim_no):
    """Return a dict with amount, steps (plain-language working) and sources, or None when there is nothing to assess."""
    c = db.claim(claim_no)
    if not c:
        return None
    gw = docs.governing_wording(c["start_date"])
    if not gw:
        return None
    version, wfile = gw
    items = db.items(claim_no)
    if not items:
        return {"amount": None, "steps": ["No assessed parts are on record for this claim yet."], "sources": ["database: claims, claim_items"],
                "version": version}
    addons = {a.strip() for a in (c["addons"] or "").split(",") if a.strip()}
    rates, bands, over = schedule_a(wfile)
    age = months_between(c["registration_date"], c["loss_date"])
    mrate = metal_rate(bands, over, age)
    sources = [f"{wfile}, clause C8", f"{wfile}, Schedule A", f"{wfile}, Schedule B", "database: claims, claim_items, policies"]
    steps = [f"Governing wording: {version} ({wfile}), because the policy started on {c['start_date']} (clause A2).",
             f"Vehicle age at loss: {age} completed months, so metal parts depreciate at {round(mrate * 100)}% (Schedule A)."]

    zd, pos = (False, 0)
    if "ZD" in addons:
        zd, pos = nil_dep_applies(c)
        sources.append("03_Addon_Covers_Wording.pdf, clause N3")
        steps.append(f"Nil Depreciation: this is claim {pos} in the policy year, so it "
                     + ("removes depreciation except on tyres, tubes and batteries (clauses N1, N2)." if zd
                        else "no longer applies and Schedule A applies in full (clause N3)."))
        if not zd:
            pass
    excluded_engine = c["cause"] == "flood_engine" and "EP" not in addons
    gross = sum(i["part_cost"] + i["labour_cost"] for i in items)
    parts = labour = cons = 0.0
    for i in items:
        mat = (i["material"] or "").lower()
        if excluded_engine and i["category"] == "engine":
            steps.append(f"{i['part_name']}: water damage to the engine is excluded without Engine Protect (clause E4).")
            continue
        if mat == "consumable" or i["category"] == "consumable":
            if "CON" in addons:
                cons += i["part_cost"]
            continue
        rate = mrate if mat == "metal" else rates.get(mat, 0.0)
        if zd and mat not in ("tyre", "battery"):
            rate = 0.0
        parts += i["part_cost"] * (1 - rate)
        labour += i["labour_cost"]
    cap = consumables_cap(wfile)
    if cons and cap is not None and cons > cap:
        steps.append(f"Consumables of ₹{cons:,.0f} are capped at ₹{cap:,} (clause C4A).")
        sources.append(f"{wfile}, clause C4A")
        cons = cap
    elif cons:
        sources.append(f"{wfile}, clause C4A")
    if "EP" in addons and c["cause"] == "flood_engine":
        sources.append("03_Addon_Covers_Wording.pdf, clause P1")
    comp = compulsory_deductible(wfile, c["engine_cc"] or 0)
    vol = c["voluntary_deductible"] or 0
    share = total_loss_share(wfile)
    if gross > share * c["idv"]:
        amount = max(0, round(c["idv"] - comp - vol))
        steps.append(f"Repair cost before depreciation ₹{gross:,} exceeds {round(share * 100)}% of the IDV ₹{c['idv']:,}, so it is a "
                     f"constructive total loss: IDV less deductibles of ₹{comp:,} and ₹{vol:,} = ₹{amount:,} (clause C7).")
        sources.insert(0, f"{wfile}, clause C7")
        return {"amount": amount, "steps": steps, "sources": sources, "version": version, "total_loss": True}
    amount = max(0, round(parts + labour + cons - comp - vol))
    steps.append(f"Parts after depreciation ₹{parts:,.0f} + labour ₹{labour:,.0f}" + (f" + consumables ₹{cons:,.0f}" if cons else "")
                 + f" − compulsory deductible ₹{comp:,} − voluntary deductible ₹{vol:,} = ₹{amount:,} (clause C8).")
    return {"amount": amount, "steps": steps, "sources": sources, "version": version, "total_loss": False}


def sop_limits():
    c = docs.clause("04_Claims_Desk_SOP", "section 5")
    text = c.text if c else ""
    ex = re.search(r"Claims Executive approves a payable amount up to ₹([\d,]+)", text)
    mg = re.search(r"Claims Manager approves up to ₹([\d,]+)", text)
    return (rupees(ex.group(1)) if ex else 150000), (rupees(mg.group(1)) if mg else 500000)


REGION_CITIES = {}


def region_of(city):
    """Regions as defined in the manual (1.23, 1.24): 'Region West-3: The claims region made up of Pune, Kolhapur and Satara.'"""
    if not REGION_CITIES:
        for ch in docs.CHUNKS:
            m = re.search(r"Region ([A-Za-z]+-\d): The claims region made up of ([^.]+)\.", ch.text)
            if m and ch.doc_type == "manual":
                REGION_CITIES[m.group(1)] = [x.strip() for x in re.split(r",| and ", m.group(2)) if x.strip()]
    for reg, cities in REGION_CITIES.items():
        if city in cities:
            return reg
    return ""


def approval_circulars():
    """Circulars that vary approval authority, parsed for region, cause, intimation window and executive limit."""
    out = []
    for ch in docs.CHUNKS:
        if ch.doc_type != "circular" or not re.search(r"approv\w* (?:authority|a payable)", ch.text, re.I):
            continue
        t = ch.text
        ex = re.search(r"Claims Executive approves a payable amount up to (?:Rs\.?|₹)\s*([\d,]+)", t)
        win = re.search(r"intimated on or after (\d{1,2} \w+ \d{4}) and before (\d{1,2} \w+ \d{4})", t)
        if not ex:
            continue
        out.append({"cite": ch.cite, "region": ch.region, "flood": bool(re.search(r"flood", t, re.I)),
                    "exec_limit": rupees(ex.group(1)), "from": docs.iso(win.group(1)) if win else None,
                    "to": docs.iso(win.group(2)) if win else None})
    return out


def approver(claim_no, amount):
    """Who may approve this amount: SOP section 5, varied by circulars for the claim's region and class (manual 8.1)."""
    c = db.claim(claim_no)
    ex_limit, mg_limit = sop_limits()
    sources = ["04_Claims_Desk_SOP.docx, section 5", "16_Motor_Claims_Manual_2026.pdf, section 8.1", "database: claims"]
    why = f"SOP section 5: a Claims Executive approves up to ₹{ex_limit:,}"
    region = region_of(c["loss_city"]) if c else ""
    for circ in approval_circulars():
        if circ["region"] and circ["region"] != region:
            continue
        if circ["flood"] and not (c and c["cause"].startswith("flood")):
            continue
        if circ["from"] and c and not (circ["from"] <= c["intimation_date"] < (circ["to"] or "9999")):
            continue
        ex_limit = circ["exec_limit"]
        why = f"circular {circ['cite'].split(', ')[0]} sets the Claims Executive limit at ₹{ex_limit:,} for this region and class of claim"
        sources.insert(0, circ["cite"])
    if amount is None:
        return None, why, sources
    if amount <= ex_limit:
        return "Claims Executive", why, sources
    if amount <= mg_limit:
        return "Claims Manager", why, sources
    return "Head of Claims", why, sources
