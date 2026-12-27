
import re


UNAUTHORIZED_PATTERNS = [
    r"\bwe will refund\b",
    r"\byour refund is guaranteed\b",
    r"\bdiscount has been applied\b",
    r"\byou will receive cashback\b",
    r"\bfree delivery is guaranteed\b",
    r"₹\s*\d+\s*(?:off|discount)",
    r"\b\d+\s*%\s*(?:off|discount)"
]

PII_PATTERNS = [
    r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)",
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    r"\b[A-Za-z0-9._-]+@(?:okaxis|okhdfcbank|ybl|paytm)\b"
]


def contains_unauthorized_promise(text: str) -> bool:

    text = text.lower()

    return any(
        re.search(pattern, text, re.IGNORECASE)
        for pattern in UNAUTHORIZED_PATTERNS
    )


def contains_sensitive_information(text: str) -> bool:

    return any(
        re.search(pattern, text, re.IGNORECASE)
        for pattern in PII_PATTERNS
    )


def validate_llm_reply(text: str | None) -> bool:
    """
    Accept only bounded, non-empty, safe model-generated text.
    """

    if not isinstance(text, str):
        return False

    text = text.strip()

    if not text or len(text) > 700:
        return False

    if "[PHONE_MASKED]" in text:
        return False

    if "[EMAIL_MASKED]" in text:
        return False

    if contains_unauthorized_promise(text):
        return False

    if contains_sensitive_information(text):
        return False

    return True
