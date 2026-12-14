"""Phase 4 tests: ChromaDB store with small hand-made vectors (no model needed),
plus a full build of the real corpus using a fake embedder."""
import json

import numpy as np
import pytest

from mfbot.chunking import chunk_documents
from mfbot.loading import load_all, read_raw
from mfbot.vectorstore import VectorStore
from mfbot.vectorstore.store import INFO_FILE, resolve_index_path

DIM = 384


def vec(*hot: int) -> list[float]:
    v = np.zeros(DIM, dtype=np.float32)
    for i in hot:
        v[i] = 1.0
    return (v / np.linalg.norm(v)).tolist()


def chunk(cid, scheme, topic, text="t"):
    return {"chunk_id": cid, "source_id": cid.split("-")[0], "text": text, "body": text, "scheme": scheme,
            "topic": topic, "chunk_type": "fact", "field": "", "url": "https://x.org", "title": "T",
            "publisher": "HDFC Mutual Fund", "official": True, "loaded_at": "2026-12-14"}


CHUNKS = [
    chunk("O3-f-lock_in", "hdfc_elss", "lock_in", "ELSS lock-in 3 years"),
    chunk("O4-f-exit_load", "hdfc_mid_cap", "exit_load", "Mid cap exit load 1%"),
    chunk("O1-f-exit_load", "hdfc_large_cap", "exit_load", "Large cap exit load 1%"),
    chunk("O11-s-0", "all", "statements", "Capital gains statement"),
]
VECS = [vec(0), vec(1), vec(1, 2), vec(3)]


@pytest.fixture()
def store(tmp_path):
    s = VectorStore(path=tmp_path / "chroma", collection_name="test_index")
    s.rebuild(CHUNKS, VECS, model_name="fake")
    return s


def test_count_matches(store):
    assert store.count() == 4


def test_nearest_chunk_first(store):
    hits = store.query(vec(0), k=2)
    assert hits[0].chunk_id == "O3-f-lock_in"
    assert hits[0].score == pytest.approx(1.0, abs=1e-3)
    assert hits[0].score > hits[1].score


def test_metadata_round_trip(store):
    h = store.query(vec(3), k=1)[0]
    assert h.metadata["topic"] == "statements" and h.metadata["official"] is True
    assert h["url"] == "https://x.org" and h["chunk_id"] == "O11-s-0"


def test_scheme_filter(store):
    hits = store.query(vec(1), k=4, where={"scheme": {"$in": ["hdfc_large_cap", "all"]}})
    assert {h.chunk_id for h in hits} == {"O1-f-exit_load", "O11-s-0"}


def test_get_by_metadata(store):
    assert [h.chunk_id for h in store.get({"topic": "lock_in"})] == ["O3-f-lock_in"]


def test_rebuild_removes_stale_chunks(store):
    store.rebuild(CHUNKS[:1], VECS[:1])
    assert store.count() == 1


def test_persisted_and_reopened(tmp_path):
    path = tmp_path / "chroma"
    VectorStore(path=path, collection_name="test_index").rebuild(CHUNKS, VECS, model_name="fake")
    again = VectorStore(path=path, collection_name="test_index")
    assert again.count() == 4
    assert again.info()["chunks"] == 4 and again.info()["embedding_model"] == "fake"


def test_length_mismatch_rejected(tmp_path):
    with pytest.raises(ValueError):
        VectorStore(path=tmp_path / "c", collection_name="test_index").rebuild(CHUNKS, VECS[:2])


def test_read_only_host_uses_tmp_copy(tmp_path, monkeypatch):
    path = tmp_path / "chroma"
    VectorStore(path=path, collection_name="test_index").rebuild(CHUNKS, VECS)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path / "tmpdir"))
    resolved = resolve_index_path(path)
    assert resolved != path and (resolved / "chroma.sqlite3").exists()
    assert VectorStore(path=path, collection_name="test_index").count() == 4


# ---------- full corpus with a fake embedder (checks every real chunk can be stored) ----------
def fake_embed(texts):
    out = []
    for t in texts:
        v = np.zeros(DIM, dtype=np.float32)
        for w in t.lower().split():
            v[hash(w) % DIM] += 1.0
        out.append((v / np.linalg.norm(v)).tolist())
    return out


def test_full_corpus_builds(tmp_path):
    raw = tmp_path / "raw"
    load_all(from_snapshots=True, out_dir=raw)
    chunks = chunk_documents(read_raw(raw))
    store = VectorStore(path=tmp_path / "chroma", collection_name="test_index")
    n = store.rebuild(chunks, fake_embed([c["text"] for c in chunks]), model_name="fake")
    assert n == len(chunks) > 150
    info = json.loads((store.path / INFO_FILE).read_text())
    assert len(info["sources"]) == 19
    elss = store.get({"$and": [{"scheme": "hdfc_elss"}, {"topic": "lock_in"}]})
    assert elss and all(h.metadata["scheme"] == "hdfc_elss" for h in elss)
