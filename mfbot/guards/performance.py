"""Phase 6 — performance / returns guard.

The assistant never quotes, computes or compares returns. Questions about
returns, CAGR, NAV movement or beating the market get a link to the official
factsheet instead. "Capital gains statement" is a statement question, not
performance, and is allowed through.
"""
from __future__ import annotations

import re

PERFORMANCE = re.compile(
    r"\breturns?\b|\bcagr\b|\bxirr\b|\bperform(ance|ed|ing|s)?\b|\btrack record\b|"
    r"\bhow (has|did) (it|the fund|this fund|hdfc[\w\s-]{0,25}) (do|done|grow|grown)\b|"
    r"\bhow much (will|would|can|could|did) (i|it|my money) (get|earn|make|gain|grow|become)\b|"
    r"\b(earn|earning|earnings|profit|profits|yield|interest rate)\b|"
    r"\bnav\b|\bnet asset value\b|"
    r"\bbeat(s|en)? (the )?(market|index|benchmark|nifty|sensex|fd)\b|\boutperform\w*\b|\bunderperform\w*\b|"
    r"\b(alpha|sharpe|sortino|beta)\b|\b1y\b|\b3y\b|\b5y\b|\bannuali[sz]ed\b|\bgrowth rate\b",
    re.I,
)
# Phrases that contain performance-looking words but are fact / statement questions.
ALLOWED = re.compile(
    r"\bcapital gains?\b|\btax returns?\b|\bincome tax return\b|\bitr\b|\bnav (cut-?off|timing|applicab)",
    re.I,
)


def is_performance(question: str) -> bool:
    cleaned = ALLOWED.sub(" ", question)
    return bool(PERFORMANCE.search(cleaned))
