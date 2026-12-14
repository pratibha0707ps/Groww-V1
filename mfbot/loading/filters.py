"""Text filters shared by all parsers.

The assistant must never quote returns, so performance text is removed as
early as possible — at load time — and can never reach a chunk or an answer.
"""
from __future__ import annotations

import re

_WS = re.compile(r"[ \t ]+")
_BLANKS = re.compile(r"\n{3,}")

# Headings whose whole section is about performance / returns.
PERFORMANCE_HEADINGS = re.compile(
    r"\b(returns?|performance|cagr|nav history|historical nav|return calculator|"
    r"sip calculator|calculator|annuali[sz]ed|peer comparison|compare (similar )?funds|"
    r"similar funds|value of investment|rank)\b",
    re.I,
)

# A single line that states a return / performance figure.
# Deliberately requires a % next to "return(s)" so fee lines such as
# "Exit load of 1.00% if redeemed within 1 year" are kept.
PERFORMANCE_LINE = re.compile(
    r"\breturns?\b.*\d+(\.\d+)?\s?%|\d+(\.\d+)?\s?%.*\breturns?\b|\bcagr\b|\bannuali[sz]ed\b|"
    r"\bsince inception\b.*\d+(\.\d+)?\s?%|"
    r"\bvalue of (investment|₹|rs)|\bnow worth\b|\bbeat(s)? the (market|benchmark|index)\b|\boutperform",
    re.I,
)


def clean_text(text: str) -> str:
    lines = [_WS.sub(" ", ln).strip() for ln in text.splitlines()]
    text = "\n".join(ln for ln in lines if ln)
    return _BLANKS.sub("\n\n", text).strip()


def is_performance_heading(heading: str) -> bool:
    return bool(heading) and bool(PERFORMANCE_HEADINGS.search(heading))


def drop_performance_lines(text: str) -> str:
    kept = [ln for ln in text.splitlines() if not PERFORMANCE_LINE.search(ln)]
    return "\n".join(kept)


def mostly_numbers(text: str, threshold: float = 0.45) -> bool:
    """True for table residue like '12.3 14.1 9.8 10,270 9,472'."""
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return True
    digits = sum(c.isdigit() or c in ".,%-₹()" for c in chars)
    return digits / len(chars) > threshold
