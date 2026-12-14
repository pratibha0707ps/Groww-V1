"""Phase 7 — turn retrieved chunks (+ LLM output) into the final answer.

Guarantees for every answer:
- ≤ 3 sentences, no URLs, no advice wording, no return figures
- exactly one source link (the cited chunk's page)
- "Last updated from sources" = the date the cited source was loaded
If the LLM is unavailable, fails, cites an unknown passage or breaks a rule,
the answer falls back to a direct quote of the best passage.
"""
from __future__ import annotations

import re
from typing import Sequence

from ..guards import clean_answer, limit_sentences, strip_links
from ..schemas import Response
from ..vectorstore.store import Hit
from .llm import LLMError
from .prompts import SYSTEM_PROMPT, build_user_prompt


def _clean_body(hit: Hit) -> str:
    body = hit.metadata.get("body") or hit.text.split("] ", 1)[-1]
    body = " ".join(body.split())
    # a chunk that starts mid-sentence (lower-case start): skip to the first full sentence
    if body and body[0].islower() and ". " in body:
        body = body.split(". ", 1)[1]
    # drop a dangling list number at the end ("... schemes. 4.")
    return re.sub(r"\s+\d+\.$", "", body).strip()


def extractive_answer(hit: Hit, extra: Hit | None = None) -> str:
    """Up to 3 sentences of the passage itself (without the [Scheme | Section | Publisher] header).

    `extra`: a second fact from the SAME source (e.g. benchmark after riskometer) — appended
    so a two-part question gets both facts while keeping one citation.
    """
    text = _clean_body(hit)
    if extra is not None:
        text = f"{text} {_clean_body(extra)}"
    return limit_sentences(strip_links(text))  # the one citation link is added separately


def _companion(hits: Sequence[Hit], first: Hit, topics: Sequence[str]) -> Hit | None:
    """A fact chunk from the same source answering the question's second topic, if any."""
    if len(topics) < 2:
        return None
    for h in hits[1:]:
        m = h.metadata
        if (m.get("source_id") == first.metadata.get("source_id") and m.get("topic") == topics[1]
                and m.get("topic") != first.metadata.get("topic")):
            return h
    return None


def _response(text: str, hit: Hit, mode: str, scheme: str | None, topic: str | None) -> Response:
    m = hit.metadata
    return Response(
        type="answer",
        answer=text,
        source={"title": m["title"], "url": m["url"]},
        last_updated=m["loaded_at"],
        scheme=scheme or (m["scheme"] if m["scheme"] != "all" else None),
        topic=topic,
        mode=mode,
    )


def compose_answer(question: str, hits: Sequence[Hit], llm=None,
                   scheme: str | None = None, topic: str | None = None,
                   topics: Sequence[str] = (), candidates: Sequence[Hit] = ()) -> Response:
    """`candidates`: wider ranked list, used only to find a same-source second fact for the fallback."""
    if not hits:
        raise ValueError("compose_answer needs at least one hit")
    by_id = {h.chunk_id: h for h in hits}

    def fallback() -> Response:
        extra = _companion(list(candidates) or list(hits), hits[0], topics)
        return _response(extractive_answer(hits[0], extra), hits[0], "extractive", scheme, topic)

    if llm is not None and getattr(llm, "available", False):
        try:
            data = llm.answer_json(SYSTEM_PROMPT, build_user_prompt(question, hits))
            text = str(data.get("answer", "")).strip()
            cited = by_id.get(str(data.get("source_id", "")).strip())
            if data.get("found") is False or not text:
                return fallback()
            if cited is not None:
                cleaned, problem = clean_answer(text)
                if cleaned and problem is None:
                    return _response(cleaned, cited, "llm", scheme, topic)
        except LLMError:
            pass  # fall through to the extractive answer

    return fallback()
