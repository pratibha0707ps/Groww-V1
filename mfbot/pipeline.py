"""Phase 7 — the whole question-answering flow:

    question -> input guards -> retrieval -> answer (Groq or extractive) -> Response

Blocked and refused questions stop at the guards: nothing is searched or sent to the LLM.
"""
from __future__ import annotations

import re

from .answer import compose_answer, get_llm
from .config import load_schemes, scheme_by_key, source_by_id
from .guards import check_input
from .retrieval import Retriever, resolve_schemes
from .schemas import Response

MAX_QUESTION_CHARS = 500
SCHEME_LIST = "HDFC Large Cap Fund, HDFC Flexi Cap Fund, HDFC ELSS Tax Saver Fund or HDFC Mid Cap Fund"
GREETING = re.compile(r"^\s*(hi+|hello+|hey+|namaste|good (morning|afternoon|evening)|thanks?( you)?|thank you|ok(ay)?)\W*$", re.I)

AMC_PAGE = "G1"  # Groww's HDFC Mutual Fund page lists every HDFC scheme
CLARIFY_MESSAGE = (
    "Which scheme do you mean: " + SCHEME_LIST + "? "
    "For example: \"What is the exit load of HDFC Mid Cap Fund?\""
)
GREETING_MESSAGE = (
    "Hi! I answer factual questions about " + SCHEME_LIST + " — like expense ratio, exit load, "
    "minimum SIP, lock-in, riskometer, benchmark, fund managers or how to download statements."
)
OUT_OF_SCOPE_MESSAGE = (
    "I only cover four HDFC Mutual Fund schemes: " + SCHEME_LIST + ". "
    "For other schemes, please check the fund house's official website or scheme documents."
)
NOT_FOUND_MESSAGE = (
    "I couldn't find that in my sources, so I won't guess. "
    "The official page below has the full scheme details."
)


def _link(source_id: str) -> dict:
    s = source_by_id(source_id)
    return {"title": s.title, "url": s.url}


class Pipeline:
    def __init__(self, retriever: Retriever | None = None, llm=None, use_llm: bool = True):
        self.retriever = retriever or Retriever()
        self._llm = llm
        self.use_llm = use_llm

    @property
    def llm(self):
        if not self.use_llm:
            return None
        if self._llm is None:
            self._llm = get_llm()
        return self._llm

    def ask(self, question: str) -> Response:
        q = " ".join((question or "").split())[:MAX_QUESTION_CHARS]
        if not q or GREETING.match(q):
            return Response("clarify", GREETING_MESSAGE, _link(AMC_PAGE))

        schemes = resolve_schemes(q)
        guard = check_input(q, schemes)
        if not guard.passed:
            return Response(guard.decision, guard.message, guard.source,
                            scheme=schemes[0] if schemes else None, topic=guard.kind)

        r = self.retriever.retrieve(q)
        if r.status == "out_of_scope":
            return Response("out_of_scope", OUT_OF_SCOPE_MESSAGE, _link(AMC_PAGE), topic=r.intent.topic)
        if r.status == "clarify":
            return Response("clarify", CLARIFY_MESSAGE, _link(AMC_PAGE), topic=r.intent.topic)
        if r.status == "not_found" or not r.hits:
            src = _link(scheme_by_key(r.scheme).official_page) if r.scheme else _link(AMC_PAGE)
            return Response("not_found", NOT_FOUND_MESSAGE, src, scheme=r.scheme, topic=r.intent.topic)

        return compose_answer(q, r.hits, self.llm, scheme=r.scheme, topic=r.intent.topic,
                              topics=r.intent.topics, candidates=r.ranked)


_pipeline: Pipeline | None = None


def ask(question: str) -> Response:
    global _pipeline
    if _pipeline is None:
        _pipeline = Pipeline()
    return _pipeline.ask(question)


def scheme_names() -> list[str]:
    return [s.display_name for s in load_schemes()]
