"""Phase 2 — Chunking. Reads storage/raw/*.json, writes storage/chunks.jsonl.

Usage:
    python scripts/chunk.py
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mfbot.chunking import chunk_documents, write_chunks  # noqa: E402
from mfbot.loading import read_raw  # noqa: E402


def main() -> int:
    docs = read_raw()
    if not docs:
        print("storage/raw/ is empty - run scripts/load.py first.")
        return 1
    chunks = chunk_documents(docs)
    path = write_chunks(chunks)

    by_source = Counter(c["source_id"] for c in chunks)
    by_topic = Counter(c["topic"] for c in chunks)
    by_type = Counter(c["chunk_type"] for c in chunks)
    longest = max(len(c["text"]) for c in chunks)

    print(f"{len(docs)} documents -> {len(chunks)} chunks "
          f"({by_type['fact']} fact, {by_type['section']} section) -> {path}")
    print("\nPer source: " + ", ".join(f"{k}={v}" for k, v in sorted(by_source.items())))
    print("Per topic:  " + ", ".join(f"{k}={v}" for k, v in by_topic.most_common()))
    print(f"Longest chunk: {longest} chars")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
