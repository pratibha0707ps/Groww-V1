"""Phase 2 tests: unit tests + 'Done when' checks on the real corpus."""
from collections import defaultdict

import pytest

from mfbot.chunking import chunk_documents, split_text
from mfbot.chunking.chunker import MAX_CHARS, fact_chunks, section_chunks
from mfbot.loading import load_all, read_raw
from mfbot.topics import ALL_TOPICS, topic_for

DOC = {
    "id": "T1", "url": "https://example.org/t1", "title": "Test source", "publisher": "HDFC Mutual Fund",
    "official": True, "kind": "html", "scheme": "hdfc_mid_cap", "loaded_at": "2026-12-14",
    "fields": {
        "expense_ratio": "0.73%",
        "exit_load": "1.00% if redeemed within 1 year",
        "fund_managers": ["Chirag Setalvad", "Dhruv Muchhal", "Third Person"],
        "launch_date": "01/01/2013",
        "scheme_name": "ignored",
    },
    "sections": [
        {"heading": "Exit Load", "text": "An Exit Load of 1.00% is payable if Units are redeemed within 1 year."},
        {"heading": "Key facts", "text": "TER: 0.73"},
        {"heading": "Tiny", "text": "Too short."},
    ],
}


# ---------- unit ----------
def test_fact_chunk_sentences_and_header():
    chunks = {c["field"]: c for c in fact_chunks(DOC)}
    assert chunks["expense_ratio"]["text"] == (
        "[HDFC Mid Cap Fund | Expense ratio (TER) | HDFC Mutual Fund] "
        "Total expense ratio (TER) of HDFC Mid Cap Fund (Direct Plan): 0.73%."
    )
    assert "scheme_name" not in chunks
    assert chunks["launch_date"]["body"].startswith("Direct Plan inception date")


def test_all_fund_managers_in_one_chunk():
    mgr = [c for c in fact_chunks(DOC) if c["topic"] == "fund_manager"]
    assert len(mgr) == 1
    assert mgr[0]["body"] == "Fund managers of HDFC Mid Cap Fund: Chirag Setalvad, Dhruv Muchhal and Third Person."


def test_single_manager_grammar():
    doc = {**DOC, "fields": {"fund_managers": ["Only One"]}}
    assert fact_chunks(doc)[0]["body"] == "Fund manager of HDFC Mid Cap Fund: Only One."


def test_factsheet_inception_is_scheme_inception():
    doc = {**DOC, "kind": "pdf", "fields": {"launch_date": "June 25, 2007"}}
    assert fact_chunks(doc)[0]["body"].startswith("Scheme inception date")


def test_key_facts_section_skipped_and_short_sections_dropped():
    ids = [c["body"] for c in chunk_documents([DOC])]
    assert "TER: 0.73" not in ids
    assert "Too short." not in ids


def test_metadata_copied():
    for c in chunk_documents([DOC]):
        for key in ("chunk_id", "source_id", "text", "scheme", "topic", "url", "title",
                    "publisher", "official", "loaded_at", "chunk_type"):
            assert c[key] not in (None, ""), key


def test_split_short_text_untouched():
    assert split_text("short text") == ["short text"]


def test_split_long_text_with_overlap():
    sentences = [f"Sentence number {i} talks about exit loads and lock-in periods in detail." for i in range(40)]
    pieces = split_text(" ".join(sentences))
    assert len(pieces) > 1
    assert all(len(p) <= MAX_CHARS for p in pieces)
    # overlap: the start of each later piece repeats text from the end of the previous one
    for prev, nxt in zip(pieces, pieces[1:]):
        first_line = nxt.split("\n")[0]
        assert first_line in prev


def test_duplicates_removed():
    assert len(chunk_documents([DOC, DOC])) == len(chunk_documents([DOC]))


@pytest.mark.parametrize("text,topic", [
    ("What is the exit load?", "exit_load"),
    ("expense ratio of flexi cap", "expense_ratio"),
    ("how to download capital gains statement", "statements"),
    ("ELSS lock in period", "lock_in"),
    ("who is the fund manager", "fund_manager"),
    ("riskometer level", "riskometer"),
    ("benchmark index", "benchmark"),
    ("minimum SIP amount", "min_investment"),
    ("stamp duty on investment", "stamp_duty"),
])
def test_topic_for(text, topic):
    assert topic_for(text) == topic


# ---------- Done-when checks on the real corpus (built from storage/snapshots) ----------
@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    raw = tmp_path_factory.mktemp("raw")
    load_all(from_snapshots=True, out_dir=raw)
    return chunk_documents(read_raw(raw))


def test_every_chunk_has_topic_and_metadata(corpus):
    assert corpus
    for c in corpus:
        assert c["topic"] in ALL_TOPICS
        assert c["url"].startswith("https://") and c["loaded_at"]


def test_no_chunk_over_1000_chars(corpus):
    assert max(len(c["text"]) for c in corpus) <= 1000


def test_each_scheme_covers_core_topics(corpus):
    topics = defaultdict(set)
    for c in corpus:
        topics[c["scheme"]].add(c["topic"])
    core = {"expense_ratio", "exit_load", "min_investment", "riskometer", "benchmark", "fund_manager"}
    for scheme in ("hdfc_large_cap", "hdfc_flexi_cap", "hdfc_elss", "hdfc_mid_cap"):
        assert core <= topics[scheme], (scheme, core - topics[scheme])
    assert "lock_in" in topics["hdfc_elss"]


def test_statement_chunks_exist(corpus):
    assert sum(c["topic"] == "statements" for c in corpus) >= 5


def test_official_manager_chunks_list_everyone(corpus):
    mgr = {c["source_id"]: c["body"] for c in corpus if c["field"] == "fund_managers"}
    assert mgr["O1"] == "Fund managers of HDFC Large Cap Fund: Rahul Baijal and Dhruv Muchhal."
    assert mgr["G2"] == "Fund managers of HDFC Large Cap Fund: Rahul Baijal, Bhagyesh Kagalkar and Gopal Agrawal."


def test_no_return_figures_in_corpus(corpus):
    import re
    bad = re.compile(r"\breturns?\b[^.\n]*\d+(\.\d+)?\s?%|since inception[^.\n]*\d+(\.\d+)?\s?%", re.I)
    assert not [c["chunk_id"] for c in corpus if bad.search(c["text"])]
