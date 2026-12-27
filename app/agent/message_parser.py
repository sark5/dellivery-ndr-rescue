import re
from dataclasses import dataclass

from app.agent.intent_classifier import Intent, classify_intent


_HINGLISH_MARKERS = {
    "haan",
    "nahi",
    "kal",
    "aaj",
    "parso",
    "bhai",
    "karo",
    "kar",
    "bhejo",
    "kya",
    "kab",
    "mera",
    "meri",
    "mujhe",
    "dekho",
    "theek",
    "hai",
    "chahiye",
    "subah",
    "dopahar",
    "shaam",
}


@dataclass(frozen=True)
class LanguageResult:
    language: str


@dataclass(frozen=True)
class ParsedMessage:
    intent: Intent
    language: LanguageResult
    normalized_text: str


def detect_language(message: str, fallback_language: str = "en") -> LanguageResult:
    """Detect message language among en, hi, ta, and hinglish."""
    text = (message or "").strip()
    if not text:
        return LanguageResult(language=fallback_language)

    if re.search(r"[\u0900-\u097F]", text):
        return LanguageResult(language="hi")

    if re.search(r"[\u0B80-\u0BFF]", text):
        return LanguageResult(language="ta")

    tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if tokens & _HINGLISH_MARKERS:
        return LanguageResult(language="hinglish")

    return LanguageResult(language=fallback_language)


def parse_message(message: str, fallback_language: str = "en") -> ParsedMessage:
    """Parse a customer message into deterministic intent and detected language."""
    normalized = re.sub(r"\s+", " ", (message or "").strip())
    return ParsedMessage(
        intent=classify_intent(normalized),
        language=detect_language(normalized, fallback_language=fallback_language),
        normalized_text=normalized,
    )
