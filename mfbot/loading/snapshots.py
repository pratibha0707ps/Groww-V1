"""Phase 1 — Loading from browser snapshots (storage/snapshots/).

Some environments can't reach the source websites directly (and Groww renders
its data with JavaScript). The pages were therefore also captured in a real
browser into small snapshot files:

    storage/snapshots/<id>.json   Groww pages: fact fields from the page JSON
    storage/snapshots/<id>.txt    Other pages: visible page text

`python scripts/load.py --from-snapshots` builds storage/raw/ from these files
instead of the network, so the index can be rebuilt offline and reproducibly.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import STORAGE_DIR, Source
from .groww import parse_groww_data
from .page_text import parse_page_text, snapshot_header

SNAPSHOT_DIR = STORAGE_DIR / "snapshots"


class SnapshotMissing(FileNotFoundError):
    pass


def snapshot_path(source: Source, snapshot_dir: Path | None = None) -> Path:
    d = snapshot_dir or SNAPSHOT_DIR
    for ext in ("json", "txt"):
        p = d / f"{source.id}.{ext}"
        if p.exists():
            return p
    raise SnapshotMissing(f"No snapshot for {source.id} in {d}")


def load_snapshot(source: Source, snapshot_dir: Path | None = None) -> tuple[dict, str]:
    """Return (parsed, captured_at) for a source's snapshot."""
    path = snapshot_path(source, snapshot_dir)
    if path.suffix == ".json":
        snap = json.loads(path.read_text(encoding="utf-8"))
        if source.kind == "groww_amc":
            page = {"amc_key_information": snap.get("amc_key_information", {})}
        else:
            page = snap.get("data", {})
        parsed = parse_groww_data(page, source.kind)
        return parsed, snap.get("captured_at", "")
    text = path.read_text(encoding="utf-8")
    return parse_page_text(text), snapshot_header(text).get("captured_at", "")
