"""Builds the search index end to end: Phase 1 -> 2 -> 3 -> 4.

    Loading   storage/snapshots (default) or live URLs  -> storage/raw/*.json
    Chunking  -> storage/chunks.jsonl
    Embedding all-MiniLM-L6-v2 (quantized ONNX)
    Store     -> storage/chroma/  (commit this folder; the app only reads it)

Usage:
    python scripts/build_index.py              # load from snapshots, then build
    python scripts/build_index.py --live       # download the 19 URLs first
    python scripts/build_index.py --skip-load  # reuse storage/raw/
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mfbot.chunking import chunk_documents, write_chunks  # noqa: E402
from mfbot.embedding import ModelMissing, get_embedder  # noqa: E402
from mfbot.embedding.embedder import MODEL_NAME  # noqa: E402
from mfbot.loading import load_all, read_raw  # noqa: E402
from mfbot.vectorstore import VectorStore  # noqa: E402

SANITY_QUERIES = [
    ("HDFC ELSS lock in period", {"scheme": {"$in": ["hdfc_elss", "all"]}}),
    ("exit load of HDFC Mid Cap Fund", {"scheme": {"$in": ["hdfc_mid_cap", "all"]}}),
    ("how to download capital gains statement", None),
]


def main(argv: list[str]) -> int:
    t0 = time.time()

    # Phase 1 — Loading
    if "--skip-load" not in argv:
        live = "--live" in argv
        print(f"[1/4] Loading ({'live URLs' if live else 'snapshots'}) ...")
        report = load_all(from_snapshots=not live)
        errors = [r for r in report if r["status"] == "error"]
        print(f"      {len(report) - len(errors)}/{len(report)} sources loaded")
        for r in errors:
            print(f"      ! {r['id']}: {r['note']}")
    docs = read_raw()
    if not docs:
        print("No documents in storage/raw/.")
        return 1

    # Phase 2 — Chunking
    print("[2/4] Chunking ...")
    chunks = chunk_documents(docs)
    write_chunks(chunks)
    print(f"      {len(docs)} documents -> {len(chunks)} chunks")

    # Phase 3 — Embedding
    print("[3/4] Embedding with all-MiniLM-L6-v2 (ONNX) ...")
    try:
        embedder = get_embedder()
    except ModelMissing as exc:
        print(f"      {exc}")
        return 1
    vectors = embedder.embed_documents([c["text"] for c in chunks])
    print(f"      {len(vectors)} vectors x {len(vectors[0])} dims")

    # Phase 4 — Vector store
    print("[4/4] Writing ChromaDB index ...")
    store = VectorStore()
    n = store.rebuild(chunks, vectors, model_name=f"{MODEL_NAME} (quantized ONNX)")
    print(f"      {n} vectors stored in {store.path}")

    print("\nSanity check (top hit per query):")
    for q, where in SANITY_QUERIES:
        hit = store.query(embedder.embed_query(q), k=1, where=where)[0]
        print(f"  {q!r}\n    -> {hit.chunk_id}  score={hit.score}  {hit.text[:90]}...")

    print(f"\nDone in {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
