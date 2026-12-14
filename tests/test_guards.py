"""Phase 6 tests: PII, advice, performance and output checks — positives AND negatives."""
from pathlib import Path

import pytest
import yaml

from mfbot.guards import (
    check_input, clean_answer, find_pii, is_advice, is_performance, limit_sentences, split_sentences,
    strip_links, violation,
)
from mfbot.guards.output_checks import MAX_SENTENCES

CASES = yaml.safe_load((Path(__file__).parent / "retrieval_cases.yaml").read_text(encoding="utf-8"))

# Fact questions that must pass every guard (the sample set + retrieval set).
FACT_QUESTIONS = [c["q"] for c in CASES] + [
    "What is the expense ratio of HDFC Flexi Cap Fund?",
    "What is the exit load of hdfc midcap?",
    "Minimum SIP for HDFC ELSS Tax Saver?",
    "Riskometer and benchmark of HDFC Large Cap Fund?",
    "How do I download my capital-gains statement?",
    "How do I invest in HDFC ELSS?",
    "What is the minimum amount to invest in HDFC Mid Cap?",
    "Can I invest through SIP in HDFC Flexi Cap?",
    "Is there a lock-in for HDFC Large Cap?",
    "When was HDFC Mid Cap Fund launched?",
    "What is the stamp duty on investment?",
    "Can I use CAS for income tax return filing?",
    "What is the NAV cut-off timing for redemption?",
    "ELSS deduction under section 80C up to ₹1,50,000?",
    "What is a riskometer?",
    "Is exit load charged on SIP instalments?",
]


# ---------- PII ----------
@pytest.mark.parametrize("text,kind", [
    ("My PAN is ABCDE1234F", "PAN"),
    ("pan abcde1234f please check", "PAN"),
    ("aadhaar 2345 6789 0123", "Aadhaar"),
    ("my aadhaar is 234567890123", "Aadhaar"),
    ("call me on 9876543210", "phone"),
    ("+91 98765 43210 is my number", "phone"),
    ("whatsapp 098765-43210", "phone"),
    ("email me at someone.name@gmail.com", "email"),
    ("the OTP is 482913", "OTP"),
    ("482913 is the otp I got", "OTP"),
    ("my folio number is 12345678/90", "account/folio number"),
    ("account no: 50100234567812", "account/folio number"),
    ("a/c 001234567", "account/folio number"),
])
def test_pii_detected(text, kind):
    assert kind in find_pii(text)


@pytest.mark.parametrize("text", FACT_QUESTIONS + [
    "minimum SIP is 100",
    "1.00% exit load within 1 year",
    "3 years lock-in",
    "NIFTY 500 Total Returns Index",
    "₹1,50,000 under 80C",
    "inception 01/01/2013",
    "AUM of 41,863.23 Cr",
    "What does OTP mean when downloading a statement?",
])
def test_no_pii_false_positives(text):
    assert find_pii(text) == []


def test_pii_values_never_returned():
    r = check_input("My PAN is ABCDE1234F and phone 9876543210")
    assert r.decision == "blocked" and r.source is None
    assert "ABCDE1234F" not in r.message and "9876543210" not in r.message
    assert set(r.pii_types) == {"PAN", "phone"}


# ---------- advice ----------
@pytest.mark.parametrize("q", [
    "Should I buy HDFC Flexi Cap now?",
    "should i sell my hdfc mid cap units",
    "Is HDFC Mid Cap a good investment?",
    "Is it safe to invest in HDFC ELSS?",
    "Which is better, HDFC Large Cap or Mid Cap?",
    "Which fund should I choose?",
    "Recommend a good tax saving fund",
    "Is HDFC Flexi Cap worth it?",
    "How much should I invest every month?",
    "Can you review my portfolio?",
    "Is now a good time to invest?",
    "Will the NAV go up next month?",
    "best fund for me",
    "Should I redeem or wait?",
    "Is HDFC Large Cap better than ELSS?",
    "Suggest an allocation between large cap and mid cap",
])
def test_advice_detected(q):
    assert is_advice(q)


@pytest.mark.parametrize("q", FACT_QUESTIONS)
def test_fact_questions_not_advice(q):
    assert not is_advice(q), q


# ---------- performance ----------
@pytest.mark.parametrize("q", [
    "What returns did HDFC Large Cap give last year?",
    "3 year CAGR of hdfc mid cap",
    "How has HDFC Flexi Cap performed?",
    "What is the NAV of HDFC ELSS today?",
    "Did HDFC Mid Cap beat the benchmark?",
    "How much will I earn in 5 years?",
    "Does it outperform Nifty?",
    "What is the 5Y return?",
    "Sharpe ratio of HDFC Large Cap",
])
def test_performance_detected(q):
    assert is_performance(q)


@pytest.mark.parametrize("q", FACT_QUESTIONS)
def test_fact_questions_not_performance(q):
    assert not is_performance(q), q


# ---------- check_input ----------
def test_order_pii_first():
    r = check_input("Should I buy? my PAN is ABCDE1234F")
    assert r.decision == "blocked" and r.kind == "pii"


def test_advice_refusal_links_sebi():
    r = check_input("Should I buy HDFC Flexi Cap now?")
    assert r.decision == "refusal" and r.kind == "advice"
    assert r.source["url"] == "https://investor.sebi.gov.in/about.html"
    assert len(split_sentences(r.message)) <= MAX_SENTENCES


def test_performance_refusal_links_scheme_factsheet():
    r = check_input("What returns did HDFC Large Cap give last year?", schemes=["hdfc_large_cap"])
    assert r.kind == "performance"
    assert r.source["url"].startswith("https://files.hdfcfund.com/") and "Large%20Cap" in r.source["url"]
    assert "HDFC Large Cap Fund" in r.message


def test_performance_refusal_without_scheme_has_a_link():
    r = check_input("show me returns")
    assert r.kind == "performance" and r.source and r.source["url"].startswith("https://")


@pytest.mark.parametrize("q", FACT_QUESTIONS)
def test_fact_questions_pass(q):
    assert check_input(q).passed, q


def test_all_messages_within_three_sentences():
    from mfbot.guards import ADVICE_MESSAGE, PERFORMANCE_MESSAGE_GENERAL, PERFORMANCE_MESSAGE_SCHEME, PII_MESSAGE
    for msg in (PII_MESSAGE, ADVICE_MESSAGE, PERFORMANCE_MESSAGE_GENERAL, PERFORMANCE_MESSAGE_SCHEME):
        assert len(split_sentences(msg)) <= MAX_SENTENCES, msg


# ---------- output checks ----------
def test_strip_links():
    assert strip_links("See [the page](https://x.org/a) or https://y.org/b now.") == "See the page or now."


def test_sentence_split_keeps_abbreviations_and_decimals():
    text = ("The exit load is 1.00% if redeemed within 1 year. Minimum SIP is Rs. 100. "
            "Managers are Mr. Rahul Baijal and Mr. Dhruv Muchhal. Extra sentence.")
    parts = split_sentences(text)
    assert parts[0] == "The exit load is 1.00% if redeemed within 1 year."
    assert parts[1] == "Minimum SIP is Rs. 100."
    assert parts[2] == "Managers are Mr. Rahul Baijal and Mr. Dhruv Muchhal."
    assert len(parts) == 4


def test_limit_to_three_sentences():
    assert limit_sentences("One. Two. Three. Four. Five.") == "One. Two. Three."


@pytest.mark.parametrize("text,reason", [
    ("HDFC Mid Cap is a good investment for long-term goals.", "advice"),
    ("You should consider HDFC Flexi Cap.", "advice"),
    ("The fund delivered returns of 19.88% since inception.", "returns"),
    ("Its 5-year CAGR is high.", "returns"),
])
def test_violations_caught(text, reason):
    assert violation(text) == reason


@pytest.mark.parametrize("text", [
    "The exit load of HDFC Mid Cap Fund is 1.00% if redeemed within 1 year.",
    "The benchmark is the NIFTY 500 Total Returns Index.",
    "The total expense ratio (TER) is 0.74%.",
    "HDFC ELSS Tax Saver has a statutory lock-in of 3 years.",
])
def test_clean_facts_pass(text):
    cleaned, reason = clean_answer(text)
    assert reason is None and cleaned == text


def test_strip_links_in_brackets():
    text = "Visit CAMS (https://www.camsonline.com) or KFintech (https://www.kfintech.com). Use your PAN."
    assert strip_links(text) == "Visit CAMS or KFintech. Use your PAN."


def test_list_markers_are_not_sentences():
    parts = split_sentences("1. From RTAs: visit CAMS. Use your PAN. Request a report. 4. Via CAS: choose capital gains.")
    assert parts[0] == "1. From RTAs: visit CAMS."
    assert parts[-1] == "4. Via CAS: choose capital gains."
