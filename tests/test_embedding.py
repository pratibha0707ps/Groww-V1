"""Phase 3 tests.

- Pooling / normalisation / batching are tested with a fake ONNX session and a
  real `tokenizers` tokenizer, so they run anywhere.
- Real-model tests run only when storage/models/all-MiniLM-L6-v2/ exists
  (after `python scripts/download_model.py`); otherwise they are skipped.
"""
from types import SimpleNamespace

import numpy as np
import pytest
from tokenizers import Tokenizer, models, pre_tokenizers

from mfbot.embedding import DIM, ChromaEmbeddingFunction, Embedder, ModelMissing, model_available
from mfbot.embedding.embedder import l2_normalize, mean_pool


# ---------- pure functions ----------
def test_mean_pool_ignores_padding():
    tokens = np.array([[[1.0, 1.0], [3.0, 3.0], [100.0, 100.0]]])  # last token is padding
    mask = np.array([[1, 1, 0]])
    assert np.allclose(mean_pool(tokens, mask), [[2.0, 2.0]])


def test_l2_normalize_gives_unit_vectors():
    v = l2_normalize(np.array([[3.0, 4.0], [0.0, 0.0]]))
    assert np.isclose(np.linalg.norm(v[0]), 1.0)
    assert np.allclose(v[1], 0.0)  # zero vector stays finite


# ---------- Embedder with a fake model ----------
def _word_tokenizer() -> Tokenizer:
    vocab = {"[PAD]": 0, "[UNK]": 1}
    for i, w in enumerate("exit load of hdfc mid cap elss lock in fund manager".split(), start=2):
        vocab[w] = i
    tok = Tokenizer(models.WordLevel(vocab=vocab, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    return tok


class FakeSession:
    """Mimics onnxruntime: returns (batch, seq, 384) token vectors derived from token ids."""

    def __init__(self, with_token_types=True):
        names = ["input_ids", "attention_mask"] + (["token_type_ids"] if with_token_types else [])
        self._inputs = [SimpleNamespace(name=n) for n in names]
        self.last_feeds = None

    def get_inputs(self):
        return self._inputs

    def run(self, _outputs, feeds):
        self.last_feeds = feeds
        ids = feeds["input_ids"]
        out = np.zeros(ids.shape + (DIM,), dtype=np.float32)
        for b in range(ids.shape[0]):
            for t in range(ids.shape[1]):
                out[b, t, ids[b, t] % DIM] = 1.0
        return [out]


def test_embed_query_shape_and_norm():
    emb = Embedder(session=FakeSession(), tokenizer=_word_tokenizer())
    v = emb.embed_query("exit load of hdfc mid cap")
    assert len(v) == DIM
    assert np.isclose(np.linalg.norm(v), 1.0, atol=1e-5)


def test_padding_does_not_change_vector():
    emb = Embedder(session=FakeSession(), tokenizer=_word_tokenizer())
    alone = emb.embed_query("elss lock in")
    batch = emb.embed_documents(["elss lock in", "exit load of hdfc mid cap fund manager"])  # forces padding
    assert np.allclose(alone, batch[0], atol=1e-6)


def test_batches_of_32():
    emb = Embedder(session=FakeSession(), tokenizer=_word_tokenizer())
    vecs = emb.embed_documents(["exit load"] * 70)
    assert len(vecs) == 70 and all(len(v) == DIM for v in vecs)


def test_only_model_inputs_are_fed():
    sess = FakeSession(with_token_types=False)
    Embedder(session=sess, tokenizer=_word_tokenizer()).embed_query("exit load")
    assert set(sess.last_feeds) == {"input_ids", "attention_mask"}


def test_chroma_adapter():
    ef = ChromaEmbeddingFunction(Embedder(session=FakeSession(), tokenizer=_word_tokenizer()))
    out = ef(["exit load", "elss lock in"])
    assert len(out) == 2 and len(out[0]) == DIM
    assert ef.name() and ef.default_space() == "cosine"


def test_missing_model_gives_clear_error(tmp_path):
    with pytest.raises(ModelMissing, match="download_model.py"):
        Embedder(model_dir=tmp_path)


def test_runtime_has_no_torch():
    lines = [ln.split("#")[0].strip().lower() for ln in open("requirements.txt", encoding="utf-8")]
    packages = [ln for ln in lines if ln]
    assert not any(p.startswith(("torch", "sentence-transformers", "sentence_transformers")) for p in packages)


# ---------- real model (skipped until downloaded) ----------
real = pytest.mark.skipif(not model_available(), reason="run scripts/download_model.py first")


@real
def test_real_model_dimension_and_norm():
    from mfbot.embedding import get_embedder
    v = get_embedder().embed_query("What is the exit load of HDFC Mid Cap Fund?")
    assert len(v) == DIM and np.isclose(np.linalg.norm(v), 1.0, atol=1e-4)


@real
def test_real_model_similarity_ordering():
    from mfbot.embedding import get_embedder
    e = get_embedder()
    q, close, far = e.embed_documents([
        "exit load of HDFC Mid Cap",
        "HDFC Mid Cap Fund exit load: 1.00% if redeemed within 1 year",
        "ELSS lock-in period is 3 years",
    ])
    assert np.dot(q, close) > np.dot(q, far)


@real
def test_real_model_file_is_quantized_size():
    from mfbot.config import settings
    assert (settings.model_dir / "model.onnx").stat().st_size / 1e6 <= 30
