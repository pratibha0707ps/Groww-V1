"""Phase 5 tests: scheme resolver, intent, and retrieval on the real corpus.

Retrieval runs twice when possible:
- always, with a stand-in bag-of-words embedder (checks filters, boosts, clarify, managers)
- with the real all-MiniLM-L6-v2 index once it has been built (skipped until then)
"""
from pathlib import Path

import pytest
import yaml

from mfbot.config import settings
from mfbot.embedding import model_available
from mfbot.retrieval import Retriever, detect_intent, mentions_out_of_scope, resolve_schemes

CASES = yaml.safe_load((Path(__file__).parent / "retrieval_cases.yaml").read_text(encoding="utf-8"))


# ---------- scheme resolver ----------
@pytest.mark.parametrize("q,expected", [
    ("exit load hdfc midcap", ["hdfc_mid_cap"]),
    ("HDFC MID CAP exit load", ["hdfc_mid_cap"]),
    ("HDFCMIDCAP", ["hdfc_mid_cap"]),
    ("mid-cap", ["hdfc_mid_cap"]),
    ("exit lod of hdfc mid cap opportunities", ["hdfc_mid_cap"]),
    ("expense ratio of hdfc flexy cap", ["hdfc_flexi_cap"]),
    ("hdfc flexicap", ["hdfc_flexi_cap"]),
    ("TER hdfc equity fund", ["hdfc_flexi_cap"]),
    ("HDFC Lrage Cap", ["hdfc_large_cap"]),
    ("hdfc top 100 benchmark", ["hdfc_large_cap"]),
    ("Large-Cap fund TER", ["hdfc_large_cap"]),
    ("HDFC Taxsavr min sip", ["hdfc_elss"]),
    ("HDFC ELSS Tax Saver Fund Direct Plan Growth", ["hdfc_elss"]),
    ("is elss an equity fund", ["hdfc_elss"]),
    ("compare large cap and mid cap exit load", ["hdfc_large_cap", "hdfc_mid_cap"]),
])
def test_resolver_matches(q, expected):
    assert resolve_schemes(q) == expected


@pytest.mark.parametrize("q", ["hdfc fund details", "equity fund", "multicap fund", "what is a riskometer",
                               "how do I download my statement", "else what"])
def test_resolver_no_false_match(q):
    assert resolve_schemes(q) == []


@pytest.mark.parametrize("q", ["HDFC Small Cap exit load", "SBI ELSS lock in", "HDFC Large and Mid Cap Fund TER",
                               "HDFC Balanced Advantage riskometer"])
def test_out_of_scope_detected(q):
    assert mentions_out_of_scope(q)


def test_in_scope_not_flagged():
    assert not mentions_out_of_scope("compare large cap and mid cap exit load")


# ---------- intent ----------
@pytest.mark.parametrize("q,topic,needs_scheme", [
    ("What is the expense ratio of flexi cap", "expense_ratio", True),
    ("Riskometer and benchmark of HDFC Large Cap", "riskometer", True),
    ("Who are the fund managers of HDFC Mid Cap Fund?", "fund_manager", True),
    ("How do I download my capital-gains statement?", "statements", False),
    ("what is a riskometer", "riskometer", False),
    ("How is the riskometer calculated?", "riskometer", False),
    ("What is the exit load?", "exit_load", True),
    ("How much do I need to start SIP in hdfc large cap", "min_investment", True),
])
def test_intent(q, topic, needs_scheme):
    i = detect_intent(q)
    assert i.topic == topic and i.needs_scheme == needs_scheme


def test_two_topics_kept():
    assert detect_intent("Riskometer and benchmark of HDFC Large Cap").topics[:2] == ("riskometer", "benchmark")


# ---------- retrieval with stand-in embedder (fixtures in conftest.py) ----------
def _hit(result, scheme, topic):
    return any(h.metadata["scheme"] == scheme and h.metadata["topic"] == topic for h in result.hits[:3])


def test_retrieval_cases_bow(bow_retriever, low_threshold):
    misses = []
    for c in CASES:
        r = bow_retriever.retrieve(c["q"])
        if r.status != "ok" or not _hit(r, c["scheme"], c["topic"]):
            misses.append((c["q"], r.status, [h.chunk_id for h in r.hits]))
    accuracy = 1 - len(misses) / len(CASES)
    assert accuracy >= 0.9, f"accuracy {accuracy:.0%}; misses: {misses}"


def test_clarify_without_scheme(bow_retriever, low_threshold):
    assert bow_retriever.retrieve("What's the exit load?").status == "clarify"
    assert bow_retriever.retrieve("expense ratio?").status == "clarify"


def test_lock_in_defaults_to_elss(bow_retriever, low_threshold):
    r = bow_retriever.retrieve("what is the lock in period")
    assert r.status == "ok" and r.schemes == ["hdfc_elss"]


def test_out_of_scope_status(bow_retriever, low_threshold):
    assert bow_retriever.retrieve("HDFC Small Cap Fund exit load").status == "out_of_scope"


def test_scheme_filter_keeps_other_schemes_out(bow_retriever, low_threshold):
    r = bow_retriever.retrieve("exit load hdfc midcap")
    assert all(h.metadata["scheme"] in ("hdfc_mid_cap", "all") for h in r.hits)


def test_manager_question_gets_full_official_list(bow_retriever, low_threshold):
    r = bow_retriever.retrieve("who manages hdfc large cap")
    top = r.hits[0]
    assert top.metadata["field"] == "fund_managers" and top.metadata["official"]
    assert "Rahul Baijal and Dhruv Muchhal" in top.text


def test_two_schemes_both_in_context(bow_retriever, low_threshold):
    r = bow_retriever.retrieve("exit load of large cap and mid cap")
    schemes = {h.metadata["scheme"] for h in r.hits}
    assert {"hdfc_large_cap", "hdfc_mid_cap"} <= schemes


def test_official_preferred_for_same_fact(bow_retriever, low_threshold):
    r = bow_retriever.retrieve("What is the expense ratio of HDFC ELSS?")
    assert r.hits[0].metadata["official"]


def test_not_found_below_threshold(bow_retriever, monkeypatch):
    import dataclasses

    from mfbot.retrieval import retriever as retriever_module
    monkeypatch.setattr(retriever_module, "settings", dataclasses.replace(settings, min_score=0.99))
    assert bow_retriever.retrieve("HDFC mid cap exit load").status == "not_found"


# ---------- retrieval with the real model + real index (after build_index.py) ----------
real_index = pytest.mark.skipif(
    not (model_available() and (settings.chroma_path / "chroma.sqlite3").exists()),
    reason="download the model and run scripts/build_index.py first",
)


@real_index
def test_retrieval_cases_real_model():
    r = Retriever()
    misses = []
    for c in CASES:
        res = r.retrieve(c["q"])
        if res.status != "ok" or not _hit(res, c["scheme"], c["topic"]):
            misses.append((c["q"], res.status, round(res.best_score, 3), [h.chunk_id for h in res.hits]))
    accuracy = 1 - len(misses) / len(CASES)
    assert accuracy >= 0.9, f"accuracy {accuracy:.0%}; misses: {misses}"


# ---------- typo correction for fact words ----------
from mfbot.retrieval.intent import correct_typos  # noqa: E402


@pytest.mark.parametrize("q,expected", [
    ("exit lod of hdfc mid cap", "exit load of hdfc mid cap"),
    ("expence ratio", "expense ratio"),
    ("statment download", "statement download"),
    ("minimun sip", "minimum sip"),
    ("what is the riskomter", "what is the riskometer"),
])
def test_typos_corrected(q, expected):
    assert correct_typos(q) == expected


@pytest.mark.parametrize("q", ["low risk", "cost of fund", "how do I invest", "Exit Load", "tax saver"])
def test_normal_words_untouched(q):
    assert correct_typos(q) == q


def test_typo_in_topic_word_still_finds_fact(bow_retriever, low_threshold):
    r = bow_retriever.retrieve("exit lod of hdfc mid cap opportunities")
    assert r.intent.topic == "exit_load"
    assert _hit(r, "hdfc_mid_cap", "exit_load")
