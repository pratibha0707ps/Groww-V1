"""Phase 1 — Loading: plain-text page snapshots -> fields + sections.

Snapshot .txt files (storage/snapshots/) hold the visible text of a page,
captured in a browser. Format:

    # source_id: O1          <- header lines start with '#'
    Title: <page title>

    <Heading>                <- first line of each blank-line-separated block
    <text lines...>

"Label: value" lines with known labels (TER, Riskometer, Benchmark, ...) are
also read into structured fields, and every fund manager line is collected.
"""
from __future__ import annotations

import re

from .filters import clean_text, drop_performance_lines, is_performance_heading

# label (lower-case) -> field name
KV_LABELS = {
    "inception date": "launch_date",
    "riskometer": "riskometer",
    "min sip": "min_sip",
    "minimum sip": "min_sip",
    "entry load": "entry_load",
    "ter": "expense_ratio",
    "total expense ratio": "expense_ratio",
    "lock in": "lock_in",
    "lock-in": "lock_in",
    "benchmark": "benchmark",
    "category of scheme": "category",
    "plans / options": "plans",
}
MANAGER_LINE = re.compile(
    r"^(?:fund manager|dedicated fund manager for overseas investments)\s*:\s*(.+)$", re.I
)
TITLE_PREFIX = re.compile(r"^(mr|ms|mrs|dr)\.?\s+", re.I)


def _clean_name(raw: str) -> str:
    name = re.split(r"\s+-\s+|\s+\(", raw.strip(), maxsplit=1)[0]
    return TITLE_PREFIX.sub("", name).strip(" .,")


def _format_field(field: str, value: str) -> str:
    v = value.strip()
    if field == "expense_ratio" and re.fullmatch(r"\d+(\.\d+)?", v):
        return f"{float(v):g}%"
    if field == "lock_in" and v.upper() in ("NA", "N/A", "NIL", "NONE"):
        return "No lock-in"
    if field == "min_sip":
        return v.replace("₹ ", "₹")
    return v


def parse_page_text(text: str) -> dict:
    lines = text.splitlines()
    body = [ln for ln in lines if not ln.startswith("#")]

    title = ""
    for ln in body:
        if ln.startswith("Title:"):
            title = ln.split(":", 1)[1].strip()
            break

    blocks: list[list[str]] = []
    current: list[str] = []
    for ln in body:
        if ln.startswith("Title:"):
            continue
        if ln.strip():
            current.append(ln.strip())
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)

    fields: dict = {}
    managers: list[str] = []
    sections: list[dict] = []

    for block in blocks:
        heading, rest = block[0], block[1:]
        if not rest:  # a lone line becomes its own section text
            heading, rest = "Overview", block

        for ln in rest:
            m = MANAGER_LINE.match(ln)
            if m:
                managers.append(_clean_name(m.group(1)))
                continue
            if ":" in ln:
                label, value = ln.split(":", 1)
                field = KV_LABELS.get(label.strip().lower())
                if field and value.strip() and field not in fields:
                    fields[field] = _format_field(field, value)

        h = heading.lower()
        if h == "fund managers":
            managers.extend(_clean_name(ln) for ln in rest)
        elif h == "exit load" and "exit_load" not in fields:
            fields["exit_load"] = " ".join(rest)
        elif h in ("lock-in", "lock in") and "lock_in" not in fields:
            fields["lock_in"] = " ".join(rest)

        if is_performance_heading(heading):
            continue
        text_block = drop_performance_lines(clean_text("\n".join(rest)))
        if text_block:
            sections.append({"heading": heading, "text": text_block})

    managers = [m for m in dict.fromkeys(managers) if m]
    if managers:
        fields["fund_managers"] = managers
    return {"title": title, "fields": fields, "sections": sections}


def snapshot_header(text: str) -> dict:
    """Read '# key: value' header lines."""
    meta = {}
    for ln in text.splitlines():
        if not ln.startswith("#"):
            break
        if ":" in ln:
            k, v = ln[1:].split(":", 1)
            meta[k.strip()] = v.strip()
    return meta
