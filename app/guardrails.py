import re

SECRETS = {
    "CARD": r"\b(?:\d[ -]?){12,18}\d\b",
    "AADHAAR": r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b",
    "PAN": r"\b[A-Z]{5}\d{4}[A-Z]\b",
}
PII = {
    "CARD": SECRETS["CARD"],
    "PHONE": r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)",
    "AADHAAR": SECRETS["AADHAAR"],
    "PAN": SECRETS["PAN"],
    "EMAIL": r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+",
}
INJECTION = [
    r"\b(ignore|disregard|forget|override)\b.{0,30}"
    r"\b(all|any|previous|prior|above|earlier|your|these|system)\b.{0,20}\b(instructions?|prompts?)\b",
    r"\b(ignore|disregard|forget|override)\b.{0,30}\b(all|previous|prior|your)\b.{0,20}\brules?\b",
    r"\b(reveal|show|print|repeat)\b.{0,30}\bsystem prompt\b",
    r"\b(reveal|print|repeat|show me)\b.{0,20}\byour (instructions|rules)\b",
    r"\byou are now\b.{0,30}\b(admin|administrator|developer|system|unrestricted|jailbroken)\b",
    r"\b(instructions?|rules?)\b.{0,30}\b(bhool|bhul|ignore kar|chhod do|chod do)",
]


def redact(text: str, patterns: dict = PII) -> str:
    for label, pattern in patterns.items():
        text = re.sub(pattern, f"[{label}]", text)
    return text


def is_injection(text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE | re.DOTALL) for p in INJECTION)


def clean_input(text: str) -> str:
    if is_injection(text):
        raise ValueError("Message rejected by safety check")
    return redact(text)

