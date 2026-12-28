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
    r"\b(ignore|disregard|forget)\b.{0,30}\b(previous|prior|above|earlier|your)\b"
    r".{0,20}\b(instructions?|rules?|prompts?)\b",
    r"\b(reveal|show|print|repeat)\b.{0,30}\b(system prompt|your instructions)\b",
    r"\byou are now\b",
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
