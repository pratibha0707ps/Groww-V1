"""Shared fixtures."""
import dataclasses

import pytest

from mfbot.chunking import chunk_documents
from mfbot.config import settings
from mfbot.loading import load_all, read_raw
from mfbot.retrieval import Retriever
from mfbot.retrieval import retriever as retriever_module
from mfbot.vectorstore import VectorStore

from .helpers import BowEmbedder


@pytest.fixture(scope="session")
def bow_retriever(tmp_path_factory):
    """Retriever over the real 185-chunk corpus, with the bag-of-words stand-in embedder."""
    tmp = tmp_path_factory.mktemp("idx")
    load_all(from_snapshots=True, out_dir=tmp / "raw")
    chunks = chunk_documents(read_raw(tmp / "raw"))
    emb = BowEmbedder()
    store = VectorStore(path=tmp / "chroma", collection_name="test_retrieval")
    store.rebuild(chunks, emb.embed_documents([c["text"] for c in chunks]))
    return Retriever(store=store, embedder=emb)


@pytest.fixture()
def low_threshold(monkeypatch):
    # bag-of-words similarities are lower than real-model ones
    monkeypatch.setattr(retriever_module, "settings", dataclasses.replace(settings, min_score=0.05))
