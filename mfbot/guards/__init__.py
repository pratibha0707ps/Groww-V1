"""Phase 6 — Guards.

check_input(question) runs before retrieval and the LLM, in this order:
    PII -> advice -> performance -> pass
Each non-pass result carries the final user message and its one link, so a
blocked or refused question never reaches the LLM.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..config import education_source, scheme_by_key, source_by_id
from .advice import is_advice
from .output_checks import clean_answer, limit_sentences, split_sentences, strip_links, violation
from .performance import is_performance
from .pii import find_pii

PII_MESSAGE = (
    "For your safety, please don't share personal details such as PAN, Aadhaar, account or folio numbers, "
    "OTPs, email addresses or phone numbers. Your message was not processed or stored. "
    "I can answer general facts about HDFC Mutual Fund schemes, like expense ratio, exit load or lock-in."
)
ADVICE_MESSAGE = (
    "I can only share facts from official sources, so I can't advise whether to buy, sell, switch or choose a fund. "
    "For a personal recommendation, please consult a SEBI-registered investment adviser; SEBI's investor website "
    "below has unbiased learning resources. I'm happy to share facts like the expense ratio, exit load or "
    "riskometer of HDFC Large Cap, Flexi Cap, ELSS Tax Saver or Mid Cap Fund."
)
PERFORMANCE_MESSAGE_SCHEME = (
    "I don't share, calculate or compare returns or NAV performance. "
    "The official performance figures for {name} are in its factsheet, linked below."
)
PERFORMANCE_MESSAGE_GENERAL = (
    "I don't share, calculate or compare returns or NAV performance. "
    "Each scheme's official factsheet on hdfcfund.com has its performance figures — name the scheme "
    "(Large Cap, Flexi Cap, ELSS Tax Saver or Mid Cap) and I'll link its factsheet. "
    "SEBI's investor website below explains how to read fund performance."
)


@dataclass
class GuardResult:
    decision: str                    # pass | blocked | refusal
    kind: str | None = None          # pii | advice | performance
    message: str = ""
    source: dict | None = None       # {"title", "url"} — the one link to show
    pii_types: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.decision == "pass"


def _link(source_id: str) -> dict:
    s = source_by_id(source_id)
    return {"title": s.title, "url": s.url}


def check_input(question: str, schemes: list[str] | None = None) -> GuardResult:
    """`schemes`: schemes named in the question (from the resolver), used for the factsheet link."""
    pii = find_pii(question)
    if pii:
        return GuardResult("blocked", "pii", PII_MESSAGE, None, pii)

    if is_advice(question):
        edu = education_source()
        return GuardResult("refusal", "advice", ADVICE_MESSAGE, {"title": edu.title, "url": edu.url})

    if is_performance(question):
        if schemes:
            sch = scheme_by_key(schemes[0])
            return GuardResult("refusal", "performance",
                               PERFORMANCE_MESSAGE_SCHEME.format(name=sch.display_name), _link(sch.factsheet))
        edu = education_source()
        return GuardResult("refusal", "performance", PERFORMANCE_MESSAGE_GENERAL, {"title": edu.title, "url": edu.url})

    return GuardResult("pass")


__all__ = ["GuardResult", "check_input", "clean_answer", "find_pii", "is_advice", "is_performance",
           "limit_sentences", "split_sentences", "strip_links", "violation"]
