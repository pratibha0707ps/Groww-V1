"""Topic labels shared by chunking (Phase 2) and intent detection (Phase 5).

One keyword map, used on both sides, so a chunk tagged `exit_load` and a
question detected as `exit_load` always mean the same thing.
"""
from __future__ import annotations

import re

# Order matters: the first matching topic wins.
TOPIC_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("statements", re.compile(r"\b(statement|cas\b|capital gains?|account statement|download (my )?statement|itr|tax report)", re.I)),
    ("riskometer", re.compile(r"\b(risk-?o-?meter|risk level|risk label|how risky|risk score)", re.I)),
    ("lock_in", re.compile(r"\b(lock[\s-]?in|locked|lockin)", re.I)),
    ("tax", re.compile(r"\b(80c|tax benefit|tax saving|deduction|section 80)", re.I)),
    ("stamp_duty", re.compile(r"\bstamp duty\b", re.I)),
    ("exit_load", re.compile(r"\b(exit load|entry load|exit charge|redemption charge|load structure|loads?)\b", re.I)),
    ("expense_ratio", re.compile(r"\b(expense ratio|ter\b|total expense|expenses?|fees?|charges?)\b", re.I)),
    ("min_investment", re.compile(r"\b(min(imum)?\.? (sip|investment|lump ?sum|amount|application)|min sip|sip amount|lump ?sum|minimum)\b", re.I)),
    ("benchmark", re.compile(r"\b(benchmark|index it tracks|tri\b)", re.I)),
    ("fund_manager", re.compile(r"\b(fund manag\w*|managers?|managed by|who manages|manages)\b", re.I)),
    ("inception", re.compile(r"\b(inception|launch(ed)?|start date|since when|how old)\b", re.I)),
    ("plans", re.compile(r"\b(plans?\s*/\s*options|idcw|growth option|direct plan|regular plan|plans? and options)\b", re.I)),
    ("how_to_invest", re.compile(r"\b(how (to|do i|can i) (invest|redeem|buy|start)|points? of acceptance|kyc|redeem|redemption)\b", re.I)),
    ("documents", re.compile(r"\b(sid|kim|scheme information document|key information memorandum|factsheet|fund facts|leaflet)\b", re.I)),
    ("category", re.compile(r"\b(category|type of (fund|scheme)|what kind|open[\s-]ended|large[\s-]?cap|mid[\s-]?cap|flexi[\s-]?cap|elss)\b", re.I)),
]

ALL_TOPICS = [t for t, _ in TOPIC_PATTERNS] + ["general"]

# Topics whose answer is specific to one scheme (Phase 5 asks "which scheme?" if none named).
SCHEME_SPECIFIC = {
    "expense_ratio", "exit_load", "min_investment", "lock_in", "riskometer",
    "benchmark", "fund_manager", "inception", "plans", "category", "stamp_duty",
}

# Structured field name (Phase 1) -> topic
FIELD_TOPICS = {
    "expense_ratio": "expense_ratio",
    "exit_load": "exit_load",
    "entry_load": "exit_load",
    "min_sip": "min_investment",
    "min_lumpsum": "min_investment",
    "lock_in": "lock_in",
    "riskometer": "riskometer",
    "benchmark": "benchmark",
    "fund_managers": "fund_manager",
    "launch_date": "inception",
    "category": "category",
    "plans": "plans",
    "stamp_duty": "stamp_duty",
}


def topic_for(text: str) -> str:
    for topic, pattern in TOPIC_PATTERNS:
        if pattern.search(text):
            return topic
    return "general"


def topic_for_section(heading: str, text: str) -> str:
    """Heading decides first (it is the most reliable signal); text is the fallback."""
    t = topic_for(heading)
    return t if t != "general" else topic_for(text[:300])
