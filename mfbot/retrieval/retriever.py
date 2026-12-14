"""Phase 5 — Retrieval: question -> best chunks (or clarify / not_found / out_of_scope).

Steps
1. Resolve scheme(s) (fuzzy) and intent (topic).
2. Out-of-scope scheme/AMC named           -> status "out_of_scope"
   Scheme-specific fact but no scheme named -> status "clarify" (lock-in defaults to ELSS)
3. Embed the question; search ChromaDB (k = TOP_K), filtered to the scheme(s) + "all".
4. Rerank: +0.15 topic match, +0.05 fact chunk on that topic, +0.05 official source,
   +0.05 "How ..." section for "how do I ...?" questions, -0.03 for section continuations.
5. Fund-manager questions always include the scheme's manager chunk(s), official first.
   If the top hit is a Groww fact and an official page states the same field, the official chunk goes first.
6. Best raw similarity below MIN_SCORE   -> status "not_found".
7. Keep the top CONTEXT_CHUNKS (at least one per named scheme).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..config import settings
from ..vectorstore.store import Hit
from .intent import Intent, correct_typos, detect_intent
from .scheme_resolver import mentions_out_of_scope, resolve_schemes

TOPIC_BOOST = 0.15
HOW_TO_BOOST = 0.05
CONTINUATION_PENALTY = 0.03
FACT_BOOST = 0.05
OFFICIAL_BOOST = 0.05
DEFAULT_LOCK_IN_SCHEME = "hdfc_elss"  # the only scheme in scope with a lock-in


@dataclass
class RetrievalResult:
    status: str                      # ok | clarify | not_found | out_of_scope
    question: str
    schemes: list[str]
    intent: Intent
    hits: list[Hit] = field(default_factory=list)        # top CONTEXT_CHUNKS, sent to the LLM
    ranked: list[Hit] = field(default_factory=list)      # every candidate, reranked
    best_score: float = 0.0

    @property
    def scheme(self) -> str | None:
        return self.schemes[0] if self.schemes else None


def _rerank_score(hit: Hit, intent: Intent) -> float:
    m = hit.metadata
    score = hit.score
    if m.get("topic") in intent.topics[:2]:
        score += TOPIC_BOOST
        if m.get("chunk_type") == "fact":
            score += FACT_BOOST
    if m.get("official"):
        score += OFFICIAL_BOOST
    # "how do I ...?" questions prefer sections that give steps ("How to ..." headings)
    if intent.is_procedural and re.search(r"\| how\b", hit.text.split("]", 1)[0], re.I):
        score += HOW_TO_BOOST
    # the start of a split section usually carries its key point; continuations rank slightly lower
    if int(m.get("part") or 0) > 0:
        score -= CONTINUATION_PENALTY
    return score


class Retriever:
    def __init__(self, store=None, embedder=None):
        # injected in tests; real instances loaded lazily on first use
        self._store = store
        self._embedder = embedder

    @property
    def store(self):
        if self._store is None:
            from ..vectorstore import get_store
            self._store = get_store()
        return self._store

    @property
    def embedder(self):
        if self._embedder is None:
            from ..embedding import get_embedder
            self._embedder = get_embedder()
        return self._embedder

    def retrieve(self, question: str) -> RetrievalResult:
        intent = detect_intent(question)
        schemes = resolve_schemes(question)
        result = RetrievalResult("ok", question, schemes, intent)

        if mentions_out_of_scope(question):
            result.status = "out_of_scope"
            return result
        if intent.needs_scheme and not schemes:
            if intent.topic == "lock_in":
                schemes = result.schemes = [DEFAULT_LOCK_IN_SCHEME]
            else:
                result.status = "clarify"
                return result

        where = {"scheme": {"$in": schemes + ["all"]}} if schemes else None
        query_text = correct_typos(question)
        raw_hits = self.store.query(self.embedder.embed_query(query_text), k=settings.top_k, where=where)
        if not raw_hits:
            result.status = "not_found"
            return result
        result.best_score = max(h.score for h in raw_hits)

        if intent.topic == "fund_manager" and schemes:
            raw_hits = self._with_manager_chunks(raw_hits, schemes)

        ranked = sorted(raw_hits, key=lambda h: _rerank_score(h, intent), reverse=True)
        ranked = self._prefer_official(ranked)
        result.ranked = ranked
        result.hits = self._pick_context(ranked, schemes)

        if result.best_score < settings.min_score:
            result.status = "not_found"
        return result

    def _with_manager_chunks(self, hits: list[Hit], schemes: list[str]) -> list[Hit]:
        """Make sure every manager chunk of the named scheme(s) is a candidate."""
        have = {h.chunk_id for h in hits}
        top = max(h.score for h in hits)
        extra = []
        for s in schemes:
            for h in self.store.get({"$and": [{"scheme": s}, {"field": "fund_managers"}]}):
                if h.chunk_id not in have:
                    h.score = top  # treat as a top match; rerank decides official vs Groww
                    extra.append(h)
        return hits + extra

    def _prefer_official(self, ranked: list[Hit]) -> list[Hit]:
        """If the top hit is a Groww fact and an official source states the same field
        for the same scheme, put the official chunk first (PRD: cite official sources)."""
        top = ranked[0]
        m = top.metadata
        if m.get("official") or m.get("chunk_type") != "fact" or not m.get("field") or m.get("scheme") == "all":
            return ranked
        for h in ranked:
            hm = h.metadata
            if hm.get("official") and hm.get("field") == m["field"] and hm.get("scheme") == m["scheme"]:
                return [h] + [x for x in ranked if x is not h]
        official = self.store.get({"$and": [{"scheme": m["scheme"]}, {"field": m["field"]}, {"official": True}]})
        if official:
            best = official[0]
            best.score = top.score
            return [best] + ranked
        return ranked

    @staticmethod
    def _pick_context(ranked: list[Hit], schemes: list[str]) -> list[Hit]:
        n = settings.context_chunks
        picked: list[Hit] = []
        # at least one chunk per named scheme (e.g. "exit load of large cap and mid cap")
        for s in schemes:
            for h in ranked:
                if h.metadata.get("scheme") == s and h not in picked:
                    picked.append(h)
                    break
        for h in ranked:
            if len(picked) >= max(n, len(schemes)):
                break
            if h not in picked:
                picked.append(h)
        # keep overall rank order
        order = {id(h): i for i, h in enumerate(ranked)}
        return sorted(picked, key=lambda h: order[id(h)])


_retriever: Retriever | None = None


def retrieve(question: str) -> RetrievalResult:
    global _retriever
    if _retriever is None:
        _retriever = Retriever()
    return _retriever.retrieve(question)
