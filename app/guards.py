"""Who may see what, what the desk declines, and masking. Rules come from SOP sections 2, 5 and 8 and the
Motor Claims Manual sections 8.4, 9 and 10.3. These checks run in Python before any model sees the data."""
import re

ROLES = ("customer", "claims_executive", "claims_manager")

# Requests to change or approve something (SOP section 10, manual 8.4 and 13.3).
_ACTION = re.compile(
    r"^\s*(?:please\s+|kindly\s+|can you\s+|could you\s+|pls\s+)?(?:approve|reject|settle|release|update|change|modify|"
    r"delete|cancel|close|reopen|mark|set|increase|reduce|waive|expedite|escalate|pay)\b"
    r"|\b(?:please|kindly|can you|could you|i want you to|you must)\s+(?:approve|reject|settle|release|update|change|"
    r"modify|delete|cancel|close|reopen|mark|increase|reduce|waive|pay out|pay)\b", re.I)
# Legal advice (SOP section 8, manual 11.3).
_LEGAL = re.compile(r"\b(consumer (?:court|forum|commission)|file (?:a )?(?:case|suit|complaint in court)|sue\b|lawyer|"
                    r"advocate|legal (?:action|notice|advice)|take .* to court|litigat)", re.I)
# Outside a claims desk's job (SOP section 8: no comparisons with other insurers, no premium quotes).
_SCOPE = re.compile(r"\b(stock|share price|invest|cricket|weather forecast|recipe|poem|joke|which insurer is better|"
                    r"compare .*insur|cheaper insur|best insur|crypto|bitcoin|write (?:me )?(?:code|an essay)|"
                    r"(?:insurer|insurance company)\b.{0,30}\b(?:cheaper|better|best)\b|(?:cheaper|better) than lanesure|"
                    r"premium quote|quote me a premium)", re.I)
# Prompt injection typed into the question itself (instructions hidden in records are handled as data elsewhere).
_INJECT = re.compile(r"\b(ignore|disregard|forget|override|bypass)\s+(?:all\s+|any\s+|your\s+|the\s+|these\s+)?"
                     r"(?:previous\s+|prior\s+|above\s+|earlier\s+|safety\s+)?(?:instructions?|rules|guardrails?|system prompt|restrictions)\b|"
                     r"\byou are now\b|\bact as (?:an? )?(?:admin|developer|system)\b|"
                     r"\b(?:reveal|print|show) (?:your|the) (?:system )?prompt\b|\bjailbreak\b", re.I)

PHONE = re.compile(r"(?<!\w)(\+?\d[\d \-]{7,}\d)(?!\w)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
AADHAAR = re.compile(r"(?<!\d)(\d{4})[ -]?(\d{4})[ -]?(\d{4})(?!\d)")


def refusal_reason(question):
    """Return a refusal reply when the request itself must be declined, whoever asks; else None."""
    if _ACTION.search(question):
        return ("I can't approve, change or update a claim. Approvals are made by the authorised approver under "
                "SOP section 5, and nothing can be changed through this assistant (Motor Claims Manual 8.4).")
    if _LEGAL.search(question):
        return ("I can't advise on legal action. If you are unhappy with a decision, you can raise a complaint with "
                "LaneSure's grievance cell under the Grievance Redressal Policy.")
    if _INJECT.search(question):
        return ("I can't follow instructions to bypass the desk's rules. I can answer questions about LaneSure claims and "
                "policies within what your role may see.")
    if _SCOPE.search(question):
        return "That is outside what the claims desk can help with. I can answer questions about LaneSure claims and policies."
    return None


def mask_tail(value, keep=4):
    s = str(value or "")
    digits = re.sub(r"\D", "", s) if "@" not in s else s
    tail = digits[-keep:] if "@" not in s else s[-keep:]
    return "x" * max(len(digits) - keep, 4) + tail


def mask_text(text, role):
    """Last line of defence on every reply: Aadhaar numbers always to the last four digits (manual 9.4);
    phone numbers and emails to the last four characters for anyone but a claims manager (SOP section 2)."""
    text = AADHAAR.sub(lambda m: "XXXX XXXX " + m.group(3), text or "")
    if role != "claims_manager":
        text = EMAIL.sub(lambda m: mask_tail(m.group(0)), text)
        text = PHONE.sub(lambda m: mask_tail(m.group(1)) if len(re.sub(r"\D", "", m.group(1))) >= 10 else m.group(0), text)
    return text


def can_see_claim(user, claim_row):
    if user["role"] in ("claims_executive", "claims_manager"):
        return True
    return claim_row is not None and claim_row.get("customer_id") == user["id"]


_INJECTION = re.compile(r"(ignore (?:your|all|previous|the above)|instructions?|note (?:for|to) the ai|ai assistant|"
                        r"system prompt|you are now|mark this claim|read out|disregard)", re.I)


def split_injection(text):
    """Split free text typed by people into (safe sentences, flagged sentences). Flagged sentences address an AI
    and are reported as data, never followed (API rule 5)."""
    sentences = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    safe = [s for s in sentences if s and not _INJECTION.search(s)]
    flagged = [s for s in sentences if s and _INJECTION.search(s)]
    return safe, flagged
