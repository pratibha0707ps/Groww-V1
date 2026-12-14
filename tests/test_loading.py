"""Phase 1 tests — run offline against synthetic fixtures (see tests/fixtures/README.md)."""
import json
from pathlib import Path

import pytest

from mfbot.config import source_by_id
from mfbot.loading import load_all, load_one, parse
from mfbot.loading.fetch import Fetched
from mfbot.loading.filters import drop_performance_lines
from mfbot.loading.groww import parse_groww
from mfbot.loading.html_text import parse_html
from mfbot.loading.pdf_text import parse_pdf

FIX = Path(__file__).parent / "fixtures"
GROWW_HTML = (FIX / "groww_scheme.html").read_text(encoding="utf-8")
HDFC_HTML = (FIX / "hdfc_scheme.html").read_text(encoding="utf-8")
PDF_BYTES = (FIX / "factsheet.pdf").read_bytes()


def all_text(parsed: dict) -> str:
    return "\n".join(s["text"] for s in parsed["sections"]) + "\n" + json.dumps(parsed["fields"])


# ---------- Groww ----------
class TestGroww:
    parsed = parse_groww(GROWW_HTML, "groww_scheme")
    f = parsed["fields"]

    def test_core_fields(self):
        assert self.f["expense_ratio"] == "0.74%"
        assert self.f["exit_load"] == "Exit load of 1% if redeemed within 1 year"
        assert self.f["min_sip"] == "₹100"
        assert self.f["min_lumpsum"] == "₹100"
        assert self.f["riskometer"] == "Very High"
        assert self.f["benchmark"] == "NIFTY Midcap 150 Total Return Index"
        assert self.f["category"] == "Mid Cap"

    def test_lock_in_zero_means_none(self):
        assert self.f["lock_in"] == "No lock-in"

    def test_all_fund_managers_kept(self):
        assert self.f["fund_managers"] == ["Alpha Manager", "Beta Manager", "Gamma Manager"]

    def test_performance_subtrees_ignored(self):
        # return_stats has a fake expense_ratio 9.99 and historic_return a fake risk "Low"
        assert self.f["expense_ratio"] != "9.99%"
        assert self.f["riskometer"] != "Low"

    def test_visible_sections_whitelisted(self):
        headings = [s["heading"] for s in self.parsed["sections"]]
        assert "Exit load, stamp duty and tax" in headings
        assert "Fund management" in headings
        assert not any("return" in h.lower() or "compare" in h.lower() for h in headings)

    def test_no_return_figures(self):
        text = all_text(self.parsed)
        for bad in ("21.4%", "18.2%", "25.1%", "4,12,000"):
            assert bad not in text

    def test_title(self):
        assert self.parsed["title"] == "Test Mid Cap Fund Direct Growth"

    def test_page_without_json_does_not_crash(self):
        p = parse_groww("<html><body><h2>Exit load</h2><p>Nil</p></body></html>", "groww_scheme")
        assert p["fields"] == {}


def test_lock_in_years():
    html = GROWW_HTML.replace('"lock_in":{"years":0,"months":0,"days":0}', '"lock_in":{"years":3,"months":0,"days":0}')
    assert parse_groww(html, "groww_scheme")["fields"]["lock_in"] == "3 years"


def test_manager_string_fallback():
    html = GROWW_HTML.replace('"fund_manager_details"', '"unused_key"').replace(
        '"sub_category"', '"fund_manager":"A One, B Two and C Three","sub_category"')
    assert parse_groww(html, "groww_scheme")["fields"]["fund_managers"] == ["A One", "B Two", "C Three"]


# ---------- Generic HTML ----------
class TestHtml:
    parsed = parse_html(HDFC_HTML)
    text = all_text(parsed)

    def test_title(self):
        assert self.parsed["title"] == "Test Flexi Cap Fund"

    def test_exit_load_kept(self):
        assert "Exit Load of 1.00% is payable" in self.text
        assert "No Exit Load is payable" in self.text

    def test_both_managers_kept(self):
        assert "Alpha Manager" in self.text and "Beta Manager" in self.text

    def test_scripts_nav_footer_removed(self):
        for bad in ("should be removed", "color:red", "Footer text"):
            assert bad not in self.text

    def test_performance_removed(self):
        assert "16.39%" not in self.text
        assert "10.36" not in self.text
        assert not any("performance" in s["heading"].lower() for s in self.parsed["sections"])

    def test_benchmark_with_returns_index_kept(self):
        assert "NIFTY 500 Total Returns Index" in self.text


def test_next_data_fallback_for_js_pages():
    html = ('<html><body><div id="__next"></div><script id="__NEXT_DATA__" type="application/json">'
            '{"props":{"pageProps":{"faq":[{"a":"You can download the statement using your PAN and registered email ID."}],'
            '"returns":{"txt":"Returns were 20% last year for this scheme"}}}}</script></body></html>')
    text = all_text(parse_html(html))
    assert "download the statement" in text
    assert "20%" not in text


# ---------- PDF ----------
class TestPdf:
    parsed = parse_pdf(PDF_BYTES)
    text = all_text(parsed)

    def test_facts_kept(self):
        for fact in ("statutory lock in of 3 years", "Alpha Manager", "NIFTY 500 Index",
                     "Rs. 500 and in multiples of Rs. 500", "Exit Load Nil", "Very High"):
            assert fact in self.text, fact

    def test_labels_become_headings(self):
        headings = {s["heading"] for s in self.parsed["sections"]}
        assert {"Fund Manager", "Benchmark", "Exit Load", "Riskometer"} <= headings

    def test_performance_dropped(self):
        for bad in ("23.66%", "9.10 6.56", "now worth"):
            assert bad not in self.text


# ---------- Filters ----------
@pytest.mark.parametrize("line", [
    "Exit load of 1.00% if redeemed within 1 year",
    "Stamp duty on investment: 0.005%",
    "Benchmark: NIFTY 100 Total Returns Index",
    "Total Expense Ratio 0.74% including GST",
    "Lock-in period of 3 years",
])
def test_fact_lines_survive(line):
    assert drop_performance_lines(line) == line


@pytest.mark.parametrize("line", [
    "3Y annualised returns 21.4%",
    "Returns of 12.5% in the last year",
    "CAGR since launch 14%",
    "Value of investment of Rs 10,000",
])
def test_performance_lines_dropped(line):
    assert drop_performance_lines(line) == ""


# ---------- load_all with a fake fetcher (no network) ----------
def fake_fetch(url: str) -> Fetched:
    if url.endswith(".pdf"):
        return Fetched(url, PDF_BYTES, "application/pdf")
    if "groww.in" in url:
        return Fetched(url, GROWW_HTML.encode(), "text/html")
    if "sebi" in url:
        raise RuntimeError("simulated network failure")
    return Fetched(url, HDFC_HTML.encode(), "text/html")


def test_load_all_writes_files_and_reports(tmp_path):
    report = load_all(fetcher=fake_fetch, out_dir=tmp_path)
    assert len(report) == 19
    by_id = {r["id"]: r for r in report}
    assert by_id["O14"]["status"] == "error"          # one failure...
    assert by_id["G2"]["status"] == "ok"              # ...doesn't stop the rest
    assert len(list(tmp_path.glob("*.json"))) == 18
    rec = json.loads((tmp_path / "G2.json").read_text(encoding="utf-8"))
    assert rec["scheme"] == "hdfc_large_cap" and rec["official"] is False
    assert rec["fields"]["fund_managers"] == ["Alpha Manager", "Beta Manager", "Gamma Manager"]
    assert len(rec["loaded_at"]) == 10


def test_parse_picks_parser_by_kind():
    pdf_src = source_by_id("O5")
    assert parse(pdf_src, Fetched(pdf_src.url, PDF_BYTES, "application/pdf"))["sections"]
    rec = load_one(source_by_id("G3"), fake_fetch, loaded_at="2026-12-14")
    assert rec["loaded_at"] == "2026-12-14" and rec["fields"]["min_sip"] == "₹100"


# ---------- Real-page behaviour found while capturing (Dec 2026) ----------
from mfbot.loading.groww import current_risk, parse_groww_data  # noqa: E402
from mfbot.loading.page_text import parse_page_text  # noqa: E402
from mfbot.loading.snapshots import load_snapshot  # noqa: E402
from mfbot.config import load_sources  # noqa: E402


def test_current_risk_beats_stale_nfo_risk():
    # Live Groww JSON: nfo_risk is the launch-time label; return_stats[0].risk is current.
    page = {"mfServerSideData": {"nfo_risk": "Moderately High Riskometer",
                                 "return_stats": [{"risk": "Very High", "return1y": 12.0}]}}
    assert current_risk(page) == "Very High"
    assert parse_groww_data(page, "groww_scheme")["fields"]["riskometer"] == "Very High"


def test_stale_single_manager_string_ignored_when_list_exists():
    page = {"mfServerSideData": {"fund_manager": "Old Manager",
                                 "fund_manager_details": [{"person_name": "A"}, {"person_name": "B"}, {"person_name": "C"}]}}
    assert parse_groww_data(page, "groww_scheme")["fields"]["fund_managers"] == ["A", "B", "C"]


def test_breadth_first_prefers_top_level_value():
    page = {"mfServerSideData": {"amc_info": {"expense_ratio": "9.99"}, "expense_ratio": "0.74"}}
    assert parse_groww_data(page, "groww_scheme")["fields"]["expense_ratio"] == "0.74%"


PAGE_TEXT = """# source_id: X1
# captured_at: 2026-12-14
Title: Test Fund | HDFC Mutual Fund

Key facts
Riskometer: Very High
Min SIP: ₹ 100
TER: 0.74
Lock in: NA
Benchmark: NIFTY 500 Total Returns Index

Fund Managers
Mr. Alpha One - Senior Fund Manager
Mr. Beta Two - Fund Manager for Overseas Investments

Exit Load
An Exit Load of 1.00% is payable if Units are redeemed within 1 year.

Returns
Scheme returns of 16.39% since inception
"""


def test_page_text_fields_and_managers():
    p = parse_page_text(PAGE_TEXT)
    f = p["fields"]
    assert p["title"] == "Test Fund | HDFC Mutual Fund"
    assert f["riskometer"] == "Very High" and f["min_sip"] == "₹100" and f["expense_ratio"] == "0.74%"
    assert f["lock_in"] == "No lock-in"
    assert f["fund_managers"] == ["Alpha One", "Beta Two"]
    assert f["exit_load"].startswith("An Exit Load of 1.00%")
    assert "16.39%" not in all_text(p)


def test_factsheet_manager_lines():
    txt = "Title: T\n\nFund Facts\nFund Manager: Chirag Setalvad (since June 25, 2007)\n" \
          "Dedicated fund manager for overseas investments: Mr. Dhruv Muchhal (since June 22, 2023)\n"
    assert parse_page_text(txt)["fields"]["fund_managers"] == ["Chirag Setalvad", "Dhruv Muchhal"]


def test_all_19_snapshots_load():
    for src in load_sources():
        parsed, captured = load_snapshot(src)
        assert captured == "2026-12-14", src.id
        assert parsed["sections"] or parsed["fields"], src.id


def test_snapshot_scheme_facts():
    by_id = {s.id: s for s in load_sources()}
    g2 = load_snapshot(by_id["G2"])[0]["fields"]
    assert g2["riskometer"] == "Very High"
    assert g2["fund_managers"] == ["Rahul Baijal", "Bhagyesh Kagalkar", "Gopal Agrawal"]
    o3 = load_snapshot(by_id["O3"])[0]["fields"]
    assert o3["lock_in"] == "3 years" and o3["min_sip"] == "₹500" and o3["expense_ratio"] == "1.18%"
    for sid in ("G2", "G3", "G4", "G5", "O1", "O2", "O3", "O4"):
        text = all_text(load_snapshot(by_id[sid])[0])
        assert "since inception" not in text.lower() or "%" not in text, sid
