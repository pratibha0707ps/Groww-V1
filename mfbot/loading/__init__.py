"""Phase 1 — Loading.

load_all() downloads every source in config/sources.yaml (exact URLs only),
parses it with the right parser and writes storage/raw/<id>.json.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Callable

from ..config import Source, load_sources, settings
from .fetch import Fetched, fetch
from .groww import parse_groww
from .html_text import parse_html
from .pdf_text import parse_pdf
from .snapshots import load_snapshot

LOW_CONTENT_CHARS = 300


def parse(source: Source, fetched: Fetched) -> dict:
    if source.kind == "pdf" or fetched.is_pdf:
        return parse_pdf(fetched.content)
    if source.kind in ("groww_scheme", "groww_amc"):
        return parse_groww(fetched.text, source.kind)
    return parse_html(fetched.text)


def build_record(source: Source, parsed: dict, loaded_at: str) -> dict:
    return {
        "id": source.id,
        "url": source.url,
        "title": source.title,
        "page_title": parsed.get("title", ""),
        "publisher": source.publisher,
        "official": source.official,
        "kind": source.kind,
        "scheme": source.scheme,
        "loaded_at": loaded_at,
        "fields": parsed.get("fields", {}),
        "sections": parsed.get("sections", []),
    }


def load_one(
    source: Source,
    fetcher: Callable[[str], Fetched] = fetch,
    loaded_at: str | None = None,
    save_original_to: Path | None = None,
) -> dict:
    fetched = fetcher(source.url)
    if save_original_to is not None:  # debugging aid: keep the downloaded page
        save_original_to.mkdir(parents=True, exist_ok=True)
        ext = "pdf" if fetched.is_pdf else "html"
        (save_original_to / f"{source.id}.{ext}").write_bytes(fetched.content)
    return build_record(source, parse(source, fetched), loaded_at or date.today().isoformat())


def load_all(
    only: list[str] | None = None,
    fetcher: Callable[[str], Fetched] = fetch,
    out_dir: Path | None = None,
    save_originals: bool = False,
    from_snapshots: bool = False,
    snapshot_dir: Path | None = None,
) -> list[dict]:
    """Load sources and write one JSON per source. Returns a report row per source.

    from_snapshots=True reads storage/snapshots/ instead of the network.
    """
    out_dir = out_dir or settings.raw_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    originals_dir = out_dir / "originals" if save_originals else None
    report = []
    for source in load_sources():
        if only and source.id not in only:
            continue
        row = {"id": source.id, "kind": source.kind, "status": "ok", "fields": 0, "sections": 0, "chars": 0, "note": ""}
        try:
            if from_snapshots:
                parsed, captured_at = load_snapshot(source, snapshot_dir)
                record = build_record(source, parsed, captured_at or date.today().isoformat())
            else:
                record = load_one(source, fetcher, save_original_to=originals_dir)
            chars = sum(len(s["text"]) for s in record["sections"]) + sum(len(str(v)) for v in record["fields"].values())
            row.update(fields=len(record["fields"]), sections=len(record["sections"]), chars=chars)
            if chars < LOW_CONTENT_CHARS:
                row.update(status="warn", note="very little text extracted")
            (out_dir / f"{source.id}.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception as exc:  # one bad source must not stop the rest
            row.update(status="error", note=str(exc)[:120])
        report.append(row)
    return report


def read_raw(raw_dir: Path | None = None) -> list[dict]:
    raw_dir = raw_dir or settings.raw_dir
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(raw_dir.glob("*.json"))]
