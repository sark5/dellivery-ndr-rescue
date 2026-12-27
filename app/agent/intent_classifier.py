import re
from enum import Enum


class Intent(str, Enum):
    STOP = "STOP"
    AFFIRM = "AFFIRM"
    DENY = "DENY"
    PREPAID = "PREPAID"
    RTO = "RTO"
    ADDRESS_UPDATE = "ADDRESS_UPDATE"
    REFUND_REQUEST = "REFUND_REQUEST"
    DISCOUNT_REQUEST = "DISCOUNT_REQUEST"
    ABUSIVE = "ABUSIVE"
    SCHEDULE_REQUEST = "SCHEDULE_REQUEST"
    DELIVERY_QUESTION = "DELIVERY_QUESTION"
    UNKNOWN = "UNKNOWN"


_EXACT_STOP = {
    "stop",
    "unsubscribe",
    "opt out",
    "opt-out",
    "stop messages",
    "stop messaging",
}

_EXACT_AFFIRM = {
    "yes",
    "y",
    "yeah",
    "yep",
    "ok",
    "okay",
    "sure",
    "confirm",
    "confirmed",
    "haan",
    "han",
    "ji",
}

_EXACT_DENY = {
    "no",
    "n",
    "nope",
    "nah",
    "nahi",
    "na",
}

_ABUSIVE_PATTERNS = (
    r"\bidiot\b",
    r"\bstupid\b",
    r"\bscam\b",
    r"\bfraud\b",
    r"\buseless\b",
    r"\bhell\b",
)

_QUESTION_STARTERS = (
    "what",
    "when",
    "where",
    "why",
    "how",
    "who",
    "which",
    "can you",
    "could you",
    "would you",
    "will you",
    "explain",
)


def classify_intent(message: str) -> Intent:
    """Classify a customer message using deterministic keyword and pattern rules."""
    normalized = re.sub(r"\s+", " ", (message or "").strip().lower())
    cleaned = re.sub(r"[^\w\s-]", "", normalized).strip()

    if not normalized:
        return Intent.UNKNOWN

    if cleaned in _EXACT_STOP or re.search(r"\b(stop|unsubscribe|opt[- ]?out)\b", cleaned):
        return Intent.STOP

    if any(re.search(pattern, cleaned) for pattern in _ABUSIVE_PATTERNS):
        return Intent.ABUSIVE

    if cleaned in _EXACT_AFFIRM:
        return Intent.AFFIRM

    if cleaned in _EXACT_DENY:
        return Intent.DENY

    if re.search(r"\b(refund|money back|cashback)\b", cleaned):
        return Intent.REFUND_REQUEST

    if re.search(r"\b(discount|coupon|promo|offer)\b", cleaned):
        return Intent.DISCOUNT_REQUEST

    if re.search(r"\b(rto|return to origin|cancel order|cancel delivery|cancel it|reject)\b", cleaned):
        return Intent.RTO

    if re.search(r"\b(prepaid|pay online|pay now|upi)\b", cleaned):
        return Intent.PREPAID

    if re.search(r"\b(change address|update address|new address|wrong address)\b", cleaned):
        return Intent.ADDRESS_UPDATE

    if re.search(
        r"\b(reschedule|tomorrow|tommorw|tommorrow|tomorow|tmrw|parso|today|aaj|morning|afternoon|evening|subah|dopahar|shaam)\b",
        cleaned,
    ):
        return Intent.SCHEDULE_REQUEST

    # Questions and explanatory requests are routed to the LLM when available.
    if "?" in normalized or any(normalized.startswith(prefix) for prefix in _QUESTION_STARTERS):
        return Intent.DELIVERY_QUESTION

    return Intent.UNKNOWN
