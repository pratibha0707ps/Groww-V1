"""Phase 10 — write the source list and disclaimer deliverables from the project config.

    docs/sources.md    table of all URLs (from config/sources.yaml)
    docs/sources.csv   same, as CSV
    docs/disclaimer.md the disclaimer snippet shown in the UI

Usage:
    python scripts/export_docs.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mfbot.config import ROOT, load_schemes, load_sources  # noqa: E402
from mfbot.content import DISCLAIMER, FACTS_ONLY_NOTE  # noqa: E402

DOCS = ROOT / "docs"
README = ROOT / "README.md"


def replace_block(name: str, content: str, path: Path = README) -> None:
    """Replace the text between <!-- NAME:START --> and <!-- NAME:END --> in the README."""
    text = path.read_text(encoding="utf-8")
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    if start not in text or end not in text:
        return
    before, rest = text.split(start, 1)
    _, after = rest.split(end, 1)
    path.write_text(f"{before}{start}\n{content.strip()}\n{end}{after}", encoding="utf-8")
SNAPSHOTS = ROOT / "storage" / "snapshots"
SCHEME_NAMES = {s.key: s.display_name for s in load_schemes()} | {"all": "All / general"}


def captured_on(source_id: str) -> str:
    j = SNAPSHOTS / f"{source_id}.json"
    if j.exists():
        return json.loads(j.read_text(encoding="utf-8")).get("captured_at", "")
    t = SNAPSHOTS / f"{source_id}.txt"
    if t.exists():
        for line in t.read_text(encoding="utf-8").splitlines():
            if line.startswith("# captured_at:"):
                return line.split(":", 1)[1].strip()
    return ""


def main() -> int:
    DOCS.mkdir(exist_ok=True)
    sources = load_sources()

    rows = [{
        "id": s.id, "publisher": s.publisher, "official": "yes" if s.official else "no",
        "type": {"groww_amc": "AMC page", "groww_scheme": "Scheme page", "html": "Web page", "pdf": "Factsheet (PDF)"}[s.kind],
        "scheme": SCHEME_NAMES[s.scheme], "title": s.title, "url": s.url, "captured_on": captured_on(s.id),
    } for s in sources]

    with (DOCS / "sources.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    official = sum(r["official"] == "yes" for r in rows)
    lines = [
        "# Source list",
        "",
        f"{len(rows)} public pages: {len(rows) - official} Groww pages (product context) and {official} official "
        "HDFC Mutual Fund / AMFI / SEBI pages. Only these exact URLs are loaded; links inside them are never followed.",
        "When Groww and an official page state the same fact, the assistant cites the official page.",
        "",
        "| # | Publisher | Type | Scheme | Page | Captured |",
        "|---|-----------|------|--------|------|----------|",
    ]
    for r in rows:
        lines.append(f"| {r['id']} | {r['publisher']} | {r['type']} | {r['scheme']} | [{r['title']}]({r['url']}) | {r['captured_on']} |")
    lines += ["", "Machine-readable copy: [`sources.csv`](sources.csv). Configuration: `config/sources.yaml`.", ""]
    (DOCS / "sources.md").write_text("\n".join(lines), encoding="utf-8")

    (DOCS / "disclaimer.md").write_text(
        "# Disclaimer snippet (used in the UI)\n\n"
        f"**Welcome-screen note:** {FACTS_ONLY_NOTE}\n\n"
        f"**Footer disclaimer (always visible under the input box):**\n\n> {DISCLAIMER}\n\n"
        "**Privacy line (under the input box):** Please don't share PAN, Aadhaar, account numbers, OTPs, "
        "email or phone numbers.\n\n"
        "Source of truth: `mfbot/content.py` (served to the UI by `GET /api/meta`).\n",
        encoding="utf-8",
    )
    table = "\n".join(lines[2:]).replace("](sources.csv)", "](docs/sources.csv)")
    replace_block("SOURCES", table)
    replace_block("DISCLAIMER", f"Shown in the UI under the input box (and the note *{FACTS_ONLY_NOTE}* on the welcome screen):\n\n> {DISCLAIMER}")
    print(f"Wrote docs/sources.md, docs/sources.csv ({len(rows)} sources) and docs/disclaimer.md; updated README")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
