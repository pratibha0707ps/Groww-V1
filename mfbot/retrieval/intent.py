"""Phase 5 — which fact is the question asking for?

Uses the shared topic map (mfbot/topics.py) plus a few question-only phrasings
("who runs", "how much to start", "how risky").
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from ..topics import SCHEME_SPECIFIC, TOPIC_PATTERNS

# Key words people misspell in fact questions ("exit lod", "expence ratio", "statment").
VOCAB = [
    "load", "exit", "entry", "expense", "ratio", "riskometer", "benchmark", "manager", "managers",
    "minimum", "lock", "statement", "statements", "capital", "gains", "inception", "category",
    "stamp", "duty", "lumpsum", "launched", "account",
]
_WORDS = re.compile(r"[A-Za-z]+")


def correct_typos(question: str) -> str:
    """Replace near-miss spellings of key words (rapidfuzz ratio >= 80, words of 3+ letters)."""
    def fix(m: re.Match) -> str:
        w = m.group(0)
        lw = w.lower()
        if len(lw) < 3 or lw in VOCAB:
            return w
        best = max(VOCAB, key=lambda v: fuzz.ratio(lw, v))
        if fuzz.ratio(lw, best) >= 80 and abs(len(lw) - len(best)) <= 2:
            return best
        return w
    return _WORDS.sub(fix, question)

# Phrasings that appear in questions but not in source text.
QUESTION_EXTRAS: list[tuple[str, re.Pattern]] = [
    ("riskometer", re.compile(r"\b(risk|risky|riskiness)\b", re.I)),
    ("fund_manager", re.compile(r"\b(who (runs|handles|looks after)|fm\b)", re.I)),
    ("min_investment", re.compile(r"\bhow much (do i need|is needed|to start|can i start|minimum)|\bstart (with|from) (rs|₹)?\s?\d", re.I)),
    ("lock_in", re.compile(r"\b(withdraw|redeem|exit) before\b|\bhow long (is|are) (my )?(money|units) (locked|stuck)", re.I)),
    ("expense_ratio", re.compile(r"\b(cost|costs|annual fee|management fee)\b", re.I)),
    ("statements", re.compile(r"\b(tax (proof|document)|cg statement|holding statement)\b", re.I)),
]

# "What is a riskometer?" / "How is the riskometer calculated?" are about the concept,
# not one scheme — no need to ask "which scheme?".
DEFINITION = re.compile(
    r"^\s*(what('?s| is| are| does)\s+(a|an)\b|what does .* mean|meaning of|define|explain|"
    r"how (is|are) (the |a )?\w+ (derived|calculated|decided|computed|updated)|"
    r"how (often|frequently))",
    re.I,
)


PROCEDURAL = re.compile(r"^\s*(how (do|can|should|to|does one)|where (can|do) i|steps to|process (to|for))\b", re.I)


@dataclass(frozen=True)
class Intent:
    topic: str              # primary topic, or "general"
    topics: tuple[str, ...]  # every topic mentioned, in priority order
    is_definition: bool
    is_procedural: bool = False  # "how do I / how can I / how to ..." — wants steps

    @property
    def needs_scheme(self) -> bool:
        return self.topic in SCHEME_SPECIFIC and not self.is_definition


def detect_intent(question: str) -> Intent:
    question = correct_typos(question)
    found: list[str] = []
    for topic, pattern in TOPIC_PATTERNS:
        if pattern.search(question) and topic not in found:
            found.append(topic)
    for topic, pattern in QUESTION_EXTRAS:
        if pattern.search(question) and topic not in found:
            found.append(topic)
    # "category" also matches scheme names ("mid cap", "elss"); keep it only when the
    # question really asks about the type of fund, or asks nothing else.
    explicit_category = re.search(r"\b(category|type|kind|what sort)\b", question, re.I)
    if "category" in found and len(found) > 1 and not explicit_category:
        found.remove("category")
    primary = found[0] if found else "general"
    return Intent(primary, tuple(found) or ("general",), bool(DEFINITION.search(question)),
                  bool(PROCEDURAL.search(question)))
