"""Phase 3 — Embedding with all-MiniLM-L6-v2 (quantized ONNX, no PyTorch).

Steps are the same as sentence-transformers' all-MiniLM-L6-v2:
    tokenize (max 256 tokens) -> transformer -> mean pooling over real tokens -> L2 normalise
Output: 384-dimensional unit vectors, so cosine similarity == dot product.

The model files live in storage/models/all-MiniLM-L6-v2/ (model.onnx + tokenizer.json),
downloaded once by scripts/download_model.py. Nothing is downloaded at runtime.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Sequence

import numpy as np

from ..config import settings

DIM = 384
MAX_TOKENS = 256
BATCH_SIZE = 32
MODEL_NAME = "all-MiniLM-L6-v2"


class ModelMissing(FileNotFoundError):
    pass


def model_files(model_dir: Path | None = None) -> tuple[Path, Path]:
    d = model_dir or settings.model_dir
    return d / "model.onnx", d / "tokenizer.json"


def model_available(model_dir: Path | None = None) -> bool:
    return all(p.exists() for p in model_files(model_dir))


def mean_pool(token_embeddings: np.ndarray, attention_mask: np.ndarray) -> np.ndarray:
    """Average token vectors, ignoring padding. (batch, seq, dim) -> (batch, dim)."""
    mask = attention_mask[..., None].astype(np.float32)
    summed = (token_embeddings * mask).sum(axis=1)
    counts = np.clip(mask.sum(axis=1), 1e-9, None)
    return summed / counts


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.clip(norms, 1e-12, None)


class Embedder:
    """Embeds text with all-MiniLM-L6-v2. Create via `get_embedder()` to share one instance."""

    def __init__(self, model_dir: Path | None = None, session=None, tokenizer=None):
        if session is None or tokenizer is None:
            onnx_path, tok_path = model_files(model_dir)
            if not (onnx_path.exists() and tok_path.exists()):
                raise ModelMissing(
                    f"Embedding model not found in {onnx_path.parent}. "
                    "Run: python scripts/download_model.py"
                )
            import onnxruntime as ort
            from tokenizers import Tokenizer

            opts = ort.SessionOptions()
            # one thread keeps memory and cold-start low on serverless hosts
            opts.intra_op_num_threads = int(os.getenv("EMBED_THREADS", "1"))
            opts.inter_op_num_threads = 1
            session = ort.InferenceSession(str(onnx_path), opts, providers=["CPUExecutionProvider"])
            tokenizer = Tokenizer.from_file(str(tok_path))

        tokenizer.enable_truncation(max_length=MAX_TOKENS)
        tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self.session = session
        self.tokenizer = tokenizer
        self.input_names = {i.name for i in session.get_inputs()}

    def _embed_batch(self, texts: Sequence[str]) -> np.ndarray:
        enc = self.tokenizer.encode_batch(list(texts))
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.input_names:
            feeds["token_type_ids"] = np.zeros_like(ids)
        feeds = {k: v for k, v in feeds.items() if k in self.input_names}
        token_embeddings = self.session.run(None, feeds)[0]  # last_hidden_state
        return l2_normalize(mean_pool(token_embeddings, mask))

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), BATCH_SIZE):
            out.extend(self._embed_batch(texts[i:i + BATCH_SIZE]).astype(np.float32).tolist())
        return out

    def embed_query(self, text: str) -> list[float]:
        return self._embed_batch([text])[0].astype(np.float32).tolist()


_instance: Embedder | None = None
_lock = threading.Lock()


def get_embedder() -> Embedder:
    """Lazily load the model once per process (warm serverless instances reuse it)."""
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = Embedder()
    return _instance


class ChromaEmbeddingFunction:
    """Adapter so ChromaDB can call our embedder (`embedding_function=` on a collection).

    The app passes vectors to Chroma explicitly, but this keeps Chroma's own
    `collection.query(query_texts=...)` working too.
    """

    def __init__(self, embedder: Embedder | None = None):
        self._embedder = embedder

    def _get(self) -> Embedder:
        return self._embedder or get_embedder()

    def __call__(self, input: Sequence[str]) -> list[list[float]]:  # noqa: A002 (Chroma's arg name)
        return self._get().embed_documents(list(input))

    def embed_query(self, input: Sequence[str]) -> list[list[float]]:  # noqa: A002
        return self._get().embed_documents(list(input))

    @staticmethod
    def name() -> str:
        return "mfbot-minilm-l6-v2-onnx"

    def get_config(self) -> dict:
        return {"model": MODEL_NAME, "dim": DIM}

    @staticmethod
    def build_from_config(config: dict) -> "ChromaEmbeddingFunction":
        return ChromaEmbeddingFunction()

    def is_legacy(self) -> bool:
        return False

    def default_space(self) -> str:
        return "cosine"

    def supported_spaces(self) -> list[str]:
        return ["cosine", "ip", "l2"]
