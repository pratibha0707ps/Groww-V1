"""Phase 6 — advice / opinion / portfolio guard.

Catches questions asking for a recommendation or a personal decision.
Fact questions that merely contain words like "invest" ("How do I invest in
HDFC ELSS?", "minimum SIP to invest") are NOT advice.
"""
from __future__ import annotations

import re

ACTIONS = r"(buy|sell|invest|redeem|switch|exit|hold|stop|continue|start|put|choose|go for|pick|keep|move|withdraw|add|book profit)"

ADVICE = re.compile(
    r"\b(should|shall) (i|we)\b[^?]{0,40}\b" + ACTIONS + r"\b"
    r"|\b(should|shall) (i|we)\b\s*(go|opt|prefer|be)\b"
    r"|\b(is|are)\b(?: it| this| that| hdfc)?[^?]{0,40}\b(good|bad|safe|worth|wise|ideal|right|suitable) "
    r"(fund|investment|option|choice|for me|to invest|time|buy|bet|idea)\b"
    r"|\b(is|are) (it|this|that|they)\s+(good|safe|worth it|wise|a good idea|better)\b"
    r"|\bworth (it|investing|buying)\b"
    r"|\bwhich\b[^?]{0,30}\b(better|best|good|should|recommend|prefer|safer)\b"
    r"|\b(better|best) (fund|scheme|option|choice|investment|for me)\b"
    r"|\b(better|safer) than\b"
    r"|\b(recommend|suggest|advise|advice|tips?)\b"
    r"|\b" + ACTIONS + r" (now|today|this (week|month|year)|right now|or (not|wait|hold|sell|buy|redeem))\b"
    r"|\bhow much (should|to|can|must) (i|we)? ?(invest|put|allocate|keep)\b"
    r"|\bhow much should\b"
    r"|\b(my|our) (portfolio|holdings|investments?|money|savings)\b"
    r"|\b(allocat\w+|rebalanc\w+|diversif\w+ my)\b"
    r"|\bgood for (me|my|a beginner|beginners|long term|retirement|tax saving)\b"
    r"|\b(will|would) (it|this|the (fund|nav|market))? ?(go up|go down|rise|fall|grow|crash|recover)\b"
    r"|\b(is now|right time|good time) to\b",
    re.I,
)


def is_advice(question: str) -> bool:
    return bool(ADVICE.search(question))
