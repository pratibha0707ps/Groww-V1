"""Phase 6 — PII guard.

Detects personal data the assistant must never accept: PAN, Aadhaar, phone
numbers, email addresses, OTPs and account / folio numbers.
Only the *types* found are returned — never the values — so nothing sensitive
is echoed, logged or stored.
"""
from __future__ import annotations

import re

_NOT_DIGIT_BEFORE = r"(?<![\d])"
_NOT_DIGIT_AFTER = r"(?![\d])"

PATTERNS: list[tuple[str, re.Pattern]] = [
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+(\.[\w-]+)+\b")),
    ("PAN", re.compile(r"\b[A-Za-z]{5}\d{4}[A-Za-z]\b")),
    ("Aadhaar", re.compile(_NOT_DIGIT_BEFORE + r"[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}" + _NOT_DIGIT_AFTER)),
    ("phone", re.compile(_NOT_DIGIT_BEFORE + r"(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}" + _NOT_DIGIT_AFTER)),
    ("OTP", re.compile(
        r"\b(otp|one[\s-]?time[\s-]?password|verification code|pin)\b\D{0,20}\d{4,8}\b|"
        r"\b\d{4,8}\b\D{0,15}\b(otp|one[\s-]?time[\s-]?password)\b",
        re.I,
    )),
    ("account/folio number", re.compile(
        r"\b(folio|account|a/c|acct|acc)\s*(no\.?|number|num|#)?\s*(is|:|-)?\s*[\dA-Za-z/]*\d{5,}[\dA-Za-z/]*",
        re.I,
    )),
    ("account/folio number", re.compile(_NOT_DIGIT_BEFORE + r"\d{9,18}" + _NOT_DIGIT_AFTER)),
]


def find_pii(text: str) -> list[str]:
    """Types of personal data found in the text (empty list = none).

    Each match is blanked out before the next pattern runs, so a phone number
    isn't also reported as an account number.
    """
    found: list[str] = []
    remaining = text
    for kind, pattern in PATTERNS:
        if pattern.search(remaining):
            if kind not in found:
                found.append(kind)
            remaining = pattern.sub(" ", remaining)
    return found


def has_pii(text: str) -> bool:
    return bool(find_pii(text))
