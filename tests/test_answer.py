"""Phase 7 tests: prompt, Groq client parsing, formatter and the full pipeline.

Groq is replaced by FakeLLM, so these run offline. A real-Groq smoke test runs
only when GROQ_API_KEY is set (and the real index exists).
"""
import json

import pytest

from mfbot.answer import GroqLLM, LLMError, build_user_prompt, compose_answer, parse_json_reply
from mfbot.answer.llm import PARAM_VARIANTS
from mfbot.guards import split_sentences
from mfbot.pipeline import Pipeline
from mfbot.vectorstore.store import Hit


class FakeLLM:
    """Stands in for GroqLLM. `reply` is a dict (sent as JSON), a raw string, or an Exception."""

    def __init__(self, reply=None, available=True):
        self.reply = reply
        self.available = available
        self.calls = []

    def answer_json(self, system, user):
        self.calls.append((system, user))
        if isinstance(self.reply, Exception):
            raise self.reply
        raw = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return parse_json_reply(raw)


class ExplodingRetriever:
    def retrieve(self, question):
        raise AssertionError("retrieval must not run for this question")


def hit(cid, body, official=True, scheme="hdfc_mid_cap", topic="exit_load", loaded="2026-12-14"):
    meta = {"source_id": cid.split("-")[0], "scheme": scheme, "topic": topic, "chunk_type": "fact", "field": "",
            "url": f"https://example.org/{cid}", "title": f"Title {cid}",
            "publisher": "HDFC Mutual Fund" if official else "Groww", "official": official,
            "loaded_at": loaded, "body": body}
    return Hit(chunk_id=cid, text=f"[HDFC Mid Cap Fund | Exit load | x] {body}", metadata=meta, score=0.8)


HITS = [
    hit("O4-f-exit_load", "Exit load of HDFC Mid Cap Fund: 1.00% if redeemed within 1 year of allotment. "
                          "No exit load after 1 year. Bonus units are exempt. Extra fourth sentence."),
    hit("G5-f-exit_load", "Exit load of HDFC Mid Cap Fund: Exit load of 1% if redeemed within 1 year.",
        official=False, loaded="2026-12-13"),
]


# ---------- prompt ----------
def test_prompt_lists_passages_with_ids_and_origin():
    p = build_user_prompt("exit load?", HITS)
    assert "[O4-f-exit_load] (HDFC Mutual Fund, official)" in p
    assert "[G5-f-exit_load] (Groww)" in p
    assert "Question: exit load?" in p


# ---------- JSON parsing ----------
@pytest.mark.parametrize("raw", [
    '{"answer": "A.", "source_id": "x", "found": true}',
    '<think>let me reason...</think>\n{"answer": "A.", "source_id": "x", "found": true}',
    '```json\n{"answer": "A.", "source_id": "x", "found": true}\n```',
    'Here you go: {"answer": "A.", "source_id": "x", "found": true}',
])
def test_parse_json_reply(raw):
    assert parse_json_reply(raw)["answer"] == "A."


@pytest.mark.parametrize("raw", ["no json here", "{not: valid}", "[1, 2]"])
def test_parse_json_reply_errors(raw):
    with pytest.raises(LLMError):
        parse_json_reply(raw)


def test_groq_without_key_is_unavailable():
    llm = GroqLLM(api_key="")
    assert not llm.available
    with pytest.raises(LLMError):
        llm.complete("s", "u")
    assert not GroqLLM(api_key="your_groq_api_key_here").available


def test_groq_falls_back_through_parameter_variants(monkeypatch):
    """If the model rejects reasoning_format / JSON mode, the next variant is tried."""
    import groq

    attempts = []

    class FakeCompletions:
        def create(self, **kwargs):
            attempts.append({k: kwargs[k] for k in ("reasoning_format", "response_format") if k in kwargs})
            if "reasoning_format" in kwargs:
                raise groq.BadRequestError("unsupported", response=_fake_response(400), body=None)
            msg = type("M", (), {"content": '{"answer": "ok", "source_id": "x", "found": true}'})
            return type("R", (), {"choices": [type("C", (), {"message": msg})]})

    llm = GroqLLM(api_key="test-key")
    llm._client = type("Client", (), {"chat": type("Chat", (), {"completions": FakeCompletions()})})()
    assert llm.answer_json("s", "u")["answer"] == "ok"
    assert attempts == [PARAM_VARIANTS[0], PARAM_VARIANTS[1]]
    llm.answer_json("s", "u")                      # second call reuses the working variant
    assert attempts[-1] == PARAM_VARIANTS[1] and len(attempts) == 3


def _fake_response(status):
    import httpx
    return httpx.Response(status, request=httpx.Request("POST", "https://api.groq.com"))


# ---------- formatter ----------
def test_llm_answer_used_and_cites_chosen_passage():
    llm = FakeLLM({"answer": "HDFC Mid Cap Fund charges a 1.00% exit load within 1 year of allotment.",
                   "source_id": "O4-f-exit_load", "found": True})
    r = compose_answer("exit load?", HITS, llm)
    assert r.type == "answer" and r.mode == "llm"
    assert r.source["url"] == "https://example.org/O4-f-exit_load"
    assert r.last_updated == "2026-12-14"


def test_last_updated_follows_cited_source():
    llm = FakeLLM({"answer": "Exit load is 1% within 1 year.", "source_id": "G5-f-exit_load", "found": True})
    r = compose_answer("exit load?", HITS, llm)
    assert r.source["url"].endswith("G5-f-exit_load") and r.last_updated == "2026-12-13"


@pytest.mark.parametrize("reply", [
    LLMError("timeout"),
    "garbage, not json",
    {"answer": "Something", "source_id": "made-up-id", "found": True},
    {"answer": "", "source_id": "O4-f-exit_load", "found": False},
    {"answer": "It is a good investment with 19.88% returns.", "source_id": "O4-f-exit_load", "found": True},
    {"answer": "You should consider this fund.", "source_id": "O4-f-exit_load", "found": True},
])
def test_falls_back_to_extractive(reply):
    r = compose_answer("exit load?", HITS, FakeLLM(reply))
    assert r.type == "answer" and r.mode == "extractive"
    assert r.answer.startswith("Exit load of HDFC Mid Cap Fund: 1.00%")
    assert r.source["url"].endswith("O4-f-exit_load")


def test_no_key_means_extractive_without_calling_llm():
    llm = FakeLLM({"answer": "x", "source_id": "O4-f-exit_load", "found": True}, available=False)
    r = compose_answer("exit load?", HITS, llm)
    assert r.mode == "extractive" and llm.calls == []


def test_answer_trimmed_to_three_sentences_and_links_removed():
    long = ("One fact about HDFC Mid Cap Fund. Second fact. Third fact. Fourth fact. "
            "See https://example.org for more.")
    r = compose_answer("q", HITS, FakeLLM({"answer": long, "source_id": "O4-f-exit_load", "found": True}))
    assert len(split_sentences(r.answer)) == 3 and "http" not in r.answer


def test_extractive_answer_is_three_sentences_max():
    r = compose_answer("q", HITS, None)
    assert len(split_sentences(r.answer)) <= 3 and "Extra fourth sentence" not in r.answer


def test_text_rendering_has_source_and_last_updated():
    t = compose_answer("q", HITS, None).text
    assert "Source: https://example.org/O4-f-exit_load" in t
    assert t.endswith("Last updated from sources: 2026-12-14")


# ---------- pipeline ----------
@pytest.mark.parametrize("q,kind", [
    ("My PAN is ABCDE1234F, what is my exit load?", "blocked"),
    ("Should I buy HDFC Flexi Cap now?", "refusal"),
    ("What returns did HDFC Large Cap give?", "refusal"),
])
def test_guarded_questions_never_reach_retrieval_or_llm(q, kind):
    llm = FakeLLM({"answer": "x", "source_id": "y", "found": True})
    r = Pipeline(retriever=ExplodingRetriever(), llm=llm).ask(q)
    assert r.type == kind and llm.calls == []


def test_blocked_has_no_link_refusals_do():
    p = Pipeline(retriever=ExplodingRetriever(), llm=FakeLLM())
    assert p.ask("my phone is 9876543210").source is None
    assert p.ask("Should I sell HDFC Mid Cap?").source["url"].startswith("https://investor.sebi.gov.in")
    perf = p.ask("3 year CAGR of hdfc mid cap")
    assert "Mid-Cap" in perf.source["url"] and perf.scheme == "hdfc_mid_cap"


def test_greeting_and_empty():
    p = Pipeline(retriever=ExplodingRetriever(), llm=FakeLLM())
    for q in ("hi", "Hello!", "thanks", "   "):
        r = p.ask(q)
        assert r.type == "clarify" and r.source


def test_clarify_and_out_of_scope(bow_retriever, low_threshold):
    p = Pipeline(retriever=bow_retriever, use_llm=False)
    c = p.ask("What is the exit load?")
    assert c.type == "clarify" and "HDFC Mid Cap Fund" in c.answer and c.source
    o = p.ask("HDFC Small Cap Fund exit load")
    assert o.type == "out_of_scope" and o.source


def test_not_found_links_scheme_page(bow_retriever, monkeypatch):
    import dataclasses

    from mfbot.config import settings
    from mfbot.retrieval import retriever as retriever_module
    monkeypatch.setattr(retriever_module, "settings", dataclasses.replace(settings, min_score=0.99))
    r = Pipeline(retriever=bow_retriever, use_llm=False).ask("exit load of HDFC Mid Cap Fund")
    assert r.type == "not_found"
    assert r.source["url"] == "https://www.hdfcfund.com/explore/mutual-funds/hdfc-mid-cap-fund/direct"


SAMPLE = [
    ("What is the expense ratio of HDFC Flexi Cap Fund?", "0.74%"),
    ("What is the exit load of hdfc midcap?", "1.00%"),
    ("Minimum SIP for HDFC ELSS Tax Saver?", "₹500"),
    ("What is the ELSS lock-in period?", "3 years"),
    ("Riskometer of HDFC Large Cap Fund?", "Very High"),
    ("Who are the fund managers of HDFC Mid Cap Fund?", "Chirag Setalvad and Dhruv Muchhal"),
    ("benchmark of hdfc top 100", "NIFTY 100"),
]


@pytest.mark.parametrize("q,expected", SAMPLE)
def test_end_to_end_extractive(bow_retriever, low_threshold, q, expected):
    r = Pipeline(retriever=bow_retriever, use_llm=False).ask(q)
    assert r.type == "answer", r
    assert expected in r.answer, r.answer
    assert r.source["url"].startswith("https://") and r.last_updated == "2026-12-14"
    assert len(split_sentences(r.answer)) <= 3


def test_statement_question_answered(bow_retriever, low_threshold):
    r = Pipeline(retriever=bow_retriever, use_llm=False).ask("How do I download my capital-gains statement?")
    assert r.type == "answer" and "hdfcfund.com" in r.source["url"]
    assert "capital gain" in r.answer.lower()


def test_end_to_end_with_llm_lists_all_managers(bow_retriever, low_threshold):
    llm = FakeLLM({"answer": "The fund managers of HDFC Large Cap Fund are Rahul Baijal and Dhruv Muchhal.",
                   "source_id": "O1-f-fund_managers", "found": True})
    r = Pipeline(retriever=bow_retriever, llm=llm).ask("who manages hdfc large cap")
    assert r.mode == "llm" and "Rahul Baijal and Dhruv Muchhal" in r.answer
    assert r.source["url"].startswith("https://www.hdfcfund.com/")
    _, user_prompt = llm.calls[0]
    assert "[O1-f-fund_managers]" in user_prompt  # the official manager chunk reached the LLM


# ---------- real Groq (only with a key + real index) ----------
def _real_ready():
    from mfbot.config import settings
    from mfbot.embedding import model_available
    return settings.has_llm and model_available() and (settings.chroma_path / "chroma.sqlite3").exists()


@pytest.mark.skipif(not _real_ready(), reason="needs GROQ_API_KEY, the model and the built index")
@pytest.mark.parametrize("q,expected", SAMPLE)
def test_real_groq_answers(q, expected):
    r = Pipeline().ask(q)
    assert r.type == "answer" and r.mode == "llm", r
    assert expected.split()[0] in r.answer
    assert len(split_sentences(r.answer)) <= 3 and "http" not in r.answer


def test_how_to_question_gets_steps(bow_retriever, low_threshold):
    r = Pipeline(retriever=bow_retriever, use_llm=False).ask("How do I download my capital-gains statement?")
    assert "CAMS" in r.answer or "KFintech" in r.answer, r.answer


def test_two_part_question_gets_both_facts_from_one_source(bow_retriever, low_threshold):
    r = Pipeline(retriever=bow_retriever, use_llm=False).ask("Riskometer and benchmark of HDFC Large Cap Fund?")
    assert "Very High" in r.answer and "NIFTY 100" in r.answer


def test_extractive_answer_has_no_inline_links(bow_retriever, low_threshold):
    r = Pipeline(retriever=bow_retriever, use_llm=False).ask("How do I download my capital-gains statement?")
    assert "http" not in r.answer and "www." not in r.answer


@pytest.mark.parametrize("q", ["exit lod of hdfc midcap", "Minimum SIP for HDFC ELSS Tax Saver?",
                               "What is the expense ratio of HDFC Flexi Cap Fund?"])
def test_official_source_cited_when_it_has_the_fact(bow_retriever, low_threshold, q):
    r = Pipeline(retriever=bow_retriever, use_llm=False).ask(q)
    assert "hdfcfund.com" in r.source["url"], r.source
