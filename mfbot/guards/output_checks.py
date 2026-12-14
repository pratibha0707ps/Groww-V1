"""Phase 6 — checks on the LLM's answer before it reaches the user.

- remove any URLs / markdown links (the app adds the one citation itself)
- keep at most 3 sentences (without breaking on "Rs.", "e.g.", "1.00%", "Mr.")
- reject text that gives advice or states returns -> caller falls back to a
  plain quote from the source
"""
from __future__ import annotations

import re

MAX_SENTENCES = 3

_MD_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)]+)\)")
_URL = re.compile(r"(https?://[^\s)\]]+|www\.[^\s)\]]+)")
_ABBREVIATIONS = ["Rs.", "rs.", "e.g.", "i.e.", "etc.", "No.", "no.", "Mr.", "Ms.", "Mrs.", "Dr.",
                  "vs.", "approx.", "Ltd.", "Co.", "Pvt.", "u/s.", "St."]
_PLACEHOLDER = "⁣"  # invisible separator used to protect dots
_SENT_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9₹\"'(])")

ADVICE_IN_ANSWER = re.compile(
    r"\b(you should|we recommend|i recommend|i suggest|you may (want|consider)|consider (investing|buying|switching)|"
    r"good (choice|option|investment|fund)|better (choice|option|fund)|best (choice|option|fund)|"
    r"worth investing|ideal for you|suitable for you|go for it)\b",
    re.I,
)
RETURNS_IN_ANSWER = re.compile(
    r"\breturns?\b[^.]{0,40}\d+(\.\d+)?\s?%|\d+(\.\d+)?\s?%[^.]{0,40}\breturns?\b|\bcagr\b|\bannuali[sz]ed\b",
    re.I,
)


def strip_links(text: str) -> str:
    text = _MD_LINK.sub(r"\1", text)
    text = _URL.sub("", text)
    text = re.sub(r"\(\s*\)", "", text)          # "CAMS ()" -> "CAMS"
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([.,;:!?])", r"\1", text)  # "KFintech ." -> "KFintech."
    return text.strip()


def split_sentences(text: str) -> list[str]:
    protected = text
    for abbr in _ABBREVIATIONS:
        protected = protected.replace(abbr, abbr.replace(".", _PLACEHOLDER))
    # list markers ("1. From RTAs", "4. Via CAS") are not sentence ends
    protected = re.sub(r"(^|(?<=[\s(]))(\d{1,2})\.(?=\s+[A-Z])", lambda m: m.group(1) + m.group(2) + _PLACEHOLDER, protected)
    # decimals like 1.00 or 0.74 are already safe: the split needs whitespace after the dot
    parts = [p.strip().replace(_PLACEHOLDER, ".") for p in _SENT_END.split(protected)]
    return [p for p in parts if p]


def limit_sentences(text: str, n: int = MAX_SENTENCES) -> str:
    return " ".join(split_sentences(text)[:n])


def violation(text: str) -> str | None:
    """Reason the answer must not be shown as-is, or None if it's fine."""
    if ADVICE_IN_ANSWER.search(text):
        return "advice"
    if RETURNS_IN_ANSWER.search(text):
        return "returns"
    return None


def clean_answer(text: str) -> tuple[str, str | None]:
    """Strip links and trim to 3 sentences. Returns (clean_text, violation_reason_or_None)."""
    cleaned = limit_sentences(strip_links(text))
    return cleaned, violation(cleaned)
