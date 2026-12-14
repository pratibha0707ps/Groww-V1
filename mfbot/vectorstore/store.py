"""Phase 4 — Vector store (ChromaDB).

One persisted collection, cosine distance. Vectors are always computed by our
own Embedder (Phase 3) and passed in explicitly, so ChromaDB never downloads a
model of its own (`embedding_function=None`).
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

import chromadb
from chromadb.config import Settings as ChromaSettings

from ..config import settings

META_KEYS = ("source_id", "scheme", "topic", "chunk_type", "field", "url", "title",
             "publisher", "official", "loaded_at", "body", "part")
INFO_FILE = "index_info.json"
ADD_BATCH = 64


@dataclass
class Hit:
    chunk_id: str
    text: str
    metadata: dict
    score: float  # cosine similarity, 1.0 = identical

    def __getitem__(self, key):  # allow hit["url"] style access in later phases
        return self.metadata[key] if key in self.metadata else getattr(self, key)


def _writable(path: Path) -> bool:
    probe = path if path.exists() else path.parent
    return os.access(probe, os.W_OK)


def resolve_index_path(path: Path) -> Path:
    """On read-only hosts (Vercel) copy the committed index to /tmp once and use that."""
    if path.exists() and (os.getenv("VERCEL") or not _writable(path)):
        tmp = Path(tempfile.gettempdir()) / "chroma"
        if not (tmp / "chroma.sqlite3").exists():
            shutil.copytree(path, tmp, dirs_exist_ok=True)
        return tmp
    return path


class VectorStore:
    def __init__(self, path: Path | None = None, collection_name: str | None = None):
        self.path = resolve_index_path(Path(path or settings.chroma_path))
        self.path.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name or settings.collection_name
        self.client = chromadb.PersistentClient(
            path=str(self.path),
            settings=ChromaSettings(anonymized_telemetry=False, allow_reset=False),
        )
        self.collection = self.client.get_or_create_collection(
            self.collection_name, metadata={"hnsw:space": "cosine"}, embedding_function=None
        )

    # ---------- build ----------
    def rebuild(self, chunks: Sequence[dict], embeddings: Sequence[Sequence[float]], model_name: str = "") -> int:
        """Drop the collection and add every chunk again (no stale chunks survive)."""
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have the same length")
        try:
            self.client.delete_collection(self.collection_name)
        except Exception:
            pass
        self.collection = self.client.create_collection(
            self.collection_name, metadata={"hnsw:space": "cosine"}, embedding_function=None
        )
        for i in range(0, len(chunks), ADD_BATCH):
            batch = chunks[i:i + ADD_BATCH]
            self.collection.add(
                ids=[c["chunk_id"] for c in batch],
                documents=[c["text"] for c in batch],
                embeddings=[list(map(float, e)) for e in embeddings[i:i + ADD_BATCH]],
                metadatas=[{k: c.get(k, "") for k in META_KEYS} for c in batch],
            )
        self._write_info(len(chunks), model_name, chunks)
        return self.count()

    def _write_info(self, n: int, model_name: str, chunks: Sequence[dict]) -> None:
        info = {
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "collection": self.collection_name,
            "chunks": n,
            "embedding_model": model_name,
            "sources": sorted({c["source_id"] for c in chunks}),
            "data_loaded_at": sorted({c["loaded_at"] for c in chunks}),
        }
        (self.path / INFO_FILE).write_text(json.dumps(info, indent=2), encoding="utf-8")

    # ---------- read ----------
    def count(self) -> int:
        return self.collection.count()

    def info(self) -> dict:
        p = self.path / INFO_FILE
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def query(self, vector: Sequence[float], k: int = 8, where: dict | None = None) -> list[Hit]:
        n = self.count()
        if n == 0:
            return []
        res = self.collection.query(
            query_embeddings=[list(map(float, vector))],
            n_results=min(k, n),
            where=where or None,
            include=["documents", "metadatas", "distances"],
        )
        hits = []
        for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]):
            hits.append(Hit(chunk_id=cid, text=doc, metadata=dict(meta), score=round(1.0 - float(dist), 4)))
        return hits

    def get(self, where: dict) -> list[Hit]:
        """All chunks matching a metadata filter (no ranking) — e.g. every manager chunk of a scheme."""
        res = self.collection.get(where=where, include=["documents", "metadatas"])
        return [Hit(chunk_id=cid, text=doc, metadata=dict(meta), score=0.0)
                for cid, doc, meta in zip(res["ids"], res["documents"], res["metadatas"])]


class IndexMissing(FileNotFoundError):
    pass


def index_exists(path: Path | None = None) -> bool:
    return (Path(path or settings.chroma_path) / "chroma.sqlite3").exists()


_store: VectorStore | None = None


def get_store() -> VectorStore:
    """One store per process (warm serverless instances reuse it).

    Never creates an empty index by accident: if storage/chroma hasn't been built,
    raise IndexMissing (the API turns this into a clear 503).
    """
    global _store
    if _store is None:
        if not index_exists():
            raise IndexMissing(f"No search index in {settings.chroma_path}. Run: python scripts/build_index.py")
        _store = VectorStore()
    return _store
