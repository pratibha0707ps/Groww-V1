"""Phase 1 — Loading: Groww mutual fund pages.

Groww pages are rendered with Next.js, so most facts sit in the embedded
`__NEXT_DATA__` JSON rather than in visible HTML. We read structured fields
from that JSON and also keep selected visible-text sections.

Groww can rename JSON keys at any time, so every field is looked up by a list
of candidate keys anywhere in the JSON tree. A field that isn't found is left
out — never guessed.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from .filters import clean_text, drop_performance_lines
from .html_text import html_to_sections, next_data, page_title

RISK_LEVELS = [
    "Low to Moderate", "Moderately High", "Very High", "Moderate", "High", "Low",
]

# field -> candidate JSON keys (checked in order)
FIELD_KEYS: dict[str, list[str]] = {
    "scheme_name": ["scheme_name", "schemeName", "fund_name", "fundName"],
    "expense_ratio": ["expense_ratio", "expenseRatio", "ter", "total_expense_ratio"],
    "exit_load": ["exit_load", "exitLoad", "exit_load_text"],
    "min_sip": ["min_sip_investment", "minSipInvestment", "min_sip_amount", "minSipAmount", "sip_min_amount", "min_sip"],
    "min_lumpsum": ["min_investment_amount", "minInvestmentAmount", "min_lumpsum", "min_lumpsum_investment", "minLumpsumInvestment"],
    "lock_in": ["lock_in", "lockIn", "lock_in_period", "lockInPeriod"],
    "riskometer": ["risk", "riskometer", "risk_level", "riskLevel", "nfo_risk", "risk_rating"],
    "benchmark": ["benchmark_name", "benchmarkName", "benchmark"],
    "category": ["sub_category", "subCategory", "category"],
    "launch_date": ["launch_date", "launchDate", "inception_date"],
    "stamp_duty": ["stamp_duty", "stampDuty"],
}
MANAGER_LIST_KEYS = ["fund_manager_details", "fundManagerDetails", "fund_managers", "fundManagers"]
MANAGER_STRING_KEYS = ["fund_manager", "fundManager"]
MANAGER_NAME_KEYS = ["person_name", "personName", "name", "manager_name", "fund_manager_name"]

# Keys whose subtrees hold performance data — never searched.
SKIP_SUBTREES = re.compile(r"return|nav|cagr|stats|chart|calculator|performance|historic|peer|similar|compare", re.I)

# Visible-text sections worth keeping on Groww pages.
KEEP_HEADINGS = re.compile(
    r"exit load|stamp duty|tax|fund manag|about|objective|fund house|minimum|expense|risk|benchmark|lock",
    re.I,
)


def _walk(node: Any, max_depth: int = 30) -> Iterable[tuple[str, Any]]:
    """Yield (key, value) pairs breadth-first, skipping performance subtrees.

    Breadth-first means a scheme's own top-level `expense_ratio` is found
    before any same-named key nested inside AMC info, holdings or similar.
    """
    queue: list[tuple[Any, int]] = [(node, 0)]
    while queue:
        current, depth = queue.pop(0)
        if depth > max_depth:
            continue
        if isinstance(current, dict):
            for key, val in current.items():
                if SKIP_SUBTREES.search(str(key)):
                    continue
                yield key, val
                if isinstance(val, (dict, list)):
                    queue.append((val, depth + 1))
        elif isinstance(current, list):
            for item in current:
                if isinstance(item, (dict, list)):
                    queue.append((item, depth + 1))


def _find_first(data: Any, keys: list[str], accept) -> Any:
    wanted = {k.lower() for k in keys}
    by_priority: dict[str, Any] = {}
    for key, val in _walk(data):
        lk = str(key).lower()
        if lk in wanted and lk not in by_priority and accept(val):
            by_priority[lk] = val
    for k in keys:
        if k.lower() in by_priority:
            return by_priority[k.lower()]
    return None


def _is_scalar(v) -> bool:
    return isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v).strip() not in ("", "null", "None")


def _fmt_money(v) -> str:
    try:
        n = float(str(v).replace(",", "").replace("₹", "").strip())
        return f"₹{n:,.0f}"
    except ValueError:
        return str(v).strip()


def _fmt_percent(v) -> str:
    s = str(v).strip()
    try:
        return f"{float(s.rstrip('%')):g}%"
    except ValueError:
        return s


def _fmt_lock_in(v) -> str | None:
    if isinstance(v, dict):
        parts = []
        for unit in ("years", "months", "days"):
            n = v.get(unit)
            if isinstance(n, (int, float)) and n > 0:
                n = int(n)
                parts.append(f"{n} {unit if n != 1 else unit[:-1]}")
        return " ".join(parts) if parts else "No lock-in"
    if _is_scalar(v):
        s = str(v).strip()
        if s in ("0", "0.0"):
            return "No lock-in"
        if s.replace(".", "").isdigit():
            return f"{s} years"
        return s
    return None


def _fmt_risk(v) -> str | None:
    if not isinstance(v, str):
        return None
    for level in RISK_LEVELS:  # longest names first
        if level.lower() in v.lower():
            return level
    return None


def current_risk(data: dict) -> str | None:
    """The scheme's *current* riskometer level.

    On live Groww pages `nfo_risk` is the risk label from the fund's launch and
    can be out of date (e.g. "Moderately High" while the current level is
    "Very High"). The current level sits in `return_stats[0].risk` — a subtree
    we otherwise skip because it holds returns — so read just that one value.
    Browser snapshots store it as `current_risk`.
    """
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if _fmt_risk(node.get("current_risk")):
                return _fmt_risk(node["current_risk"])
            rs = node.get("return_stats")
            if isinstance(rs, list) and rs and isinstance(rs[0], dict) and _fmt_risk(rs[0].get("risk")):
                return _fmt_risk(rs[0]["risk"])
            stack.extend(v for k, v in node.items() if isinstance(v, dict) and not SKIP_SUBTREES.search(k))
    return None


def extract_fields(data: dict) -> dict:
    fields: dict[str, Any] = {}
    for name, keys in FIELD_KEYS.items():
        if name == "lock_in":
            val = _find_first(data, keys, lambda v: isinstance(v, dict) or _is_scalar(v))
            val = _fmt_lock_in(val) if val is not None else None
        elif name == "riskometer":
            val = current_risk(data) or _fmt_risk(_find_first(data, keys, lambda v: _fmt_risk(v) is not None))
        else:
            val = _find_first(data, keys, _is_scalar)
            if val is not None:
                if name == "expense_ratio":
                    val = _fmt_percent(val)
                elif name in ("min_sip", "min_lumpsum"):
                    val = _fmt_money(val)
                else:
                    val = str(val).strip()
        if val:
            fields[name] = val

    managers = extract_managers(data)
    if managers:
        fields["fund_managers"] = managers
    return fields


def extract_managers(data: dict) -> list[str]:
    """Every fund manager named on the page, in page order, without duplicates."""
    names: list[str] = []
    lists = _find_first(data, MANAGER_LIST_KEYS, lambda v: isinstance(v, list) and len(v) > 0)
    if lists:
        for item in lists:
            if isinstance(item, dict):
                for k in MANAGER_NAME_KEYS:
                    if _is_scalar(item.get(k)):
                        names.append(str(item[k]).strip())
                        break
            elif _is_scalar(item):
                names.append(str(item).strip())
    if not names:
        s = _find_first(data, MANAGER_STRING_KEYS, _is_scalar)
        if s:
            names = [n.strip() for n in re.split(r",|;|\band\b|&", str(s)) if n.strip()]
    return list(dict.fromkeys(names))


AMC_INFO_LABELS = {
    "fund_house": "Fund house",
    "asset_management_company": "Asset management company",
    "amc_incorporation_date": "Incorporation date",
    "sponsor_name": "Sponsors",
    "trustee_organisation": "Trustee",
    "md": "Managing Director",
    "ceo": "CEO",
    "cio": "Investment heads",
    "compliance_officer": "Compliance officer",
    "investor_service_officer": "Investor service officer",
    "address": "Address",
}


def amc_sections(page: dict) -> list[dict]:
    """Key information block of the Groww AMC page (live JSON or snapshot)."""
    info = _find_first(page, ["amc_key_information", "key_information"], lambda v: isinstance(v, dict))
    if not info:
        return []
    lines = []
    for key, label in AMC_INFO_LABELS.items():
        val = info.get(key)
        if isinstance(val, list):
            val = ", ".join(str(v) for v in val if v)
        if _is_scalar(val):
            val = str(val).strip()
            if key == "amc_incorporation_date":
                val = val[:10]
            lines.append(f"{label}: {val}")
    return [{"heading": "HDFC Mutual Fund - key information", "text": "\n".join(lines)}] if lines else []


def parse_groww_data(page: dict, kind: str) -> dict:
    """Parse Groww page data (the `pageProps` JSON). Used for live pages and snapshots."""
    if kind == "groww_amc":
        return {"title": "HDFC Mutual Fund (Groww AMC page)", "fields": {}, "sections": amc_sections(page)}

    fields = extract_fields(page)
    sections = []
    desc = _find_first(page, ["description"], lambda v: isinstance(v, str) and len(v) > 40)
    if desc:
        text = drop_performance_lines(clean_text(re.sub(r"<[^>]+>", " ", desc)))
        if text:
            sections.append({"heading": "Investment objective", "text": text})
    return {"title": fields.get("scheme_name", ""), "fields": fields, "sections": sections}


def parse_groww(html: str, kind: str) -> dict:
    """Parse a live Groww page. kind = 'groww_scheme' or 'groww_amc'."""
    data = next_data(html) or {}
    page = data.get("props", {}).get("pageProps", data) if data else {}

    parsed = parse_groww_data(page, kind) if page else {"title": "", "fields": {}, "sections": []}

    for sec in html_to_sections(html):
        if kind == "groww_amc" or KEEP_HEADINGS.search(sec["heading"]):
            parsed["sections"].append(sec)

    parsed["title"] = parsed["title"] or page_title(html)
    return parsed
