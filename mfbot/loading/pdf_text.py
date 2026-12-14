"""Phase 1 — Loading: PDF factsheets -> sections of clean text.

Factsheet PDFs mix fact labels with performance tables. We keep the text,
split it at known factsheet labels, and drop performance lines/tables.
"""
from __future__ import annotations

import io
import re

from pypdf import PdfReader

from .filters import clean_text, drop_performance_lines, is_performance_heading, mostly_numbers

# Labels that start a new section in HDFC "Fund Facts" sheets.
LABELS = [
    "Investment Objective", "Investment Strategy", "Category of Scheme", "Fund Manager",
    "Inception Date", "Benchmark", "Minimum Application Amount", "Minimum Investment",
    "Plans / Options", "Exit Load", "Total Expense Ratio", "Riskometer", "Product Labelling",
    "Lock-in", "Lock in", "Scheme riskometer", "Load Structure", "SIP",
]
_LABEL_RE = re.compile(r"^\W*(" + "|".join(re.escape(l) for l in LABELS) + r")\b", re.I)


def pdf_to_text(content: bytes) -> list[str]:
    reader = PdfReader(io.BytesIO(content))
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # a broken page shouldn't fail the document
            pages.append("")
    return pages


def parse_pdf(content: bytes) -> dict:
    pages = pdf_to_text(content)
    title = ""
    sections: list[dict] = []
    heading = "Fund facts"
    buffer: list[str] = []

    def flush():
        text = drop_performance_lines(clean_text("\n".join(buffer)))
        if text and not is_performance_heading(heading) and not mostly_numbers(text):
            sections.append({"heading": heading, "text": text})

    for page_no, page_text in enumerate(pages, start=1):
        for line in clean_text(page_text).splitlines():
            if not title and len(line) > 8:
                title = line[:150]
            m = _LABEL_RE.match(line)
            if m:
                flush()
                heading = m.group(1).strip().title()
                buffer = [line]
            elif len(line) < 90 and is_performance_heading(line):
                # e.g. "Performance - Regular Plan": start a section that flush() will drop
                flush()
                heading = line
                buffer = []
            else:
                buffer.append(line)
        # page break: start a fresh section
        flush()
        heading = f"Fund facts (page {page_no + 1})"
        buffer = []

    return {"title": title, "fields": {}, "sections": sections}
