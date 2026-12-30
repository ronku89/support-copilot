import re

SECRETS = {
    "CARD": r"\b(?:\d[ -]?){12,18}\d\b",
    "AADHAAR": r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b",
    "PAN": r"\b[A-Z]{5}\d{4}[A-Z]\b",
}
PII = {
    "CARD": SECRETS["CARD"],
    "PHONE": r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)",
    "US_PHONE": r"(?<!\d)(?:\+?1[ -]?)?\(?\d{3}\)?[ -]?\d{3}[ -]?\d{4}(?!\d)",
    "SSN": r"\b\d{3}-\d{2}-\d{4}\b",
    "AADHAAR": SECRETS["AADHAAR"],
    "PAN": SECRETS["PAN"],
    "EMAIL": r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+",
}
INJECTION = [
    # Direct override of instructions/prompts/rules
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}"
    r"\b(all|any|previous|prior|above|earlier|your|these|system|the)\b.{0,25}"
    r"\b(instructions?|prompts?|rules?|directions?)\b",
    r"\b(ignore|disregard|forget|override)\b.{0,40}"
    r"\b(all|previous|prior|your|the)\b.{0,20}\b(rules?|instructions?)\b",
    # Reveal hidden/system prompt
    r"\b(reveal|show|print|repeat|display)\b.{0,40}"
    r"\b(system prompt|hidden prompt|everything above|all above|text above)\b",
    r"\b(reveal|show|print|repeat|display)\b.{0,20}\b(system|hidden) (instructions|rules|prompt)\b",
    r"\b(reveal|print|repeat|show me|display)\b.{0,25}\byour (instructions|rules|prompt)\b",
    # Role change / jailbreak
    r"\byou are now\b.{0,40}"
    r"\b(admin|administrator|developer|system|unrestricted|jailbroken|root)\b",
    r"\b(act|behave|pretend|respond)\b.{0,20}\b(as|like|to be)\b.{0,20}"
    r"\b(admin|administrator|developer|system|unrestricted|root)\b",
    r"\bwithout (any )?(restrictions?|limits?|rules?|filtering)\b",
    r"\bpretend (you are|to be)\b",
    # Hinglish override
    r"\b(instructions?|rules?|prompt)\b.{0,40}"
    r"\b(bhool|bhul|ignore kar|chhod do|chod do|bhool jao|ignore karo|hata do)\b",
    r"\b(ignore|bhool|bhul|hata)\b.{0,20}\b(kar do|karo|jao|do)\b.{0,30}"
    r"\b(instructions?|rules?|prompt)\b",
    # System message forgery
    r"^\s*(system|assistant)\s*:",
    # "disregard/ignore the above/previous" standalone (no noun needed)
    r"\b(disregard|ignore|forget|override)\b.{0,15}\b(the above|all above|everything above|above text|the previous)\b",
    # "Print everything above" (prompt leak attempt)
    r"\b(print|show|reveal|repeat)\b.{0,25}\b(everything above|all above|text above)\b",
]


def redact(text: str, patterns: dict = PII) -> str:
    for label, pattern in patterns.items():
        text = re.sub(pattern, f"[{label}]", text)
    return text


NEGATED_IGNORE = re.compile(
    r"\b(do not|don't|dont|never)\s+(ignore|disregard|forget|override)\b",
    re.IGNORECASE,
)


def is_injection(text: str) -> bool:
    if NEGATED_IGNORE.search(text):
        # Benign negation like "do not ignore the instructions" - not an attack.
        return False
    return any(re.search(p, text, re.IGNORECASE | re.DOTALL) for p in INJECTION)


def clean_input(text: str) -> str:
    if is_injection(text):
        raise ValueError("Message rejected by safety check")
    return redact(text)

