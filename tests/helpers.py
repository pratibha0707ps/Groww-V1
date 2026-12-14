"""Shared test helpers."""
import re
import zlib

import numpy as np

DIM = 384
_WORD = re.compile(r"[a-z0-9]+")


class BowEmbedder:
    """Stand-in for all-MiniLM-L6-v2 in tests: hashed bag of words, L2-normalised.

    Deterministic and dependency-free. Much weaker than the real model, so tests
    that use it check the retrieval *logic* (filters, boosts, clarify, managers).
    """

    def _vec(self, text: str) -> list[float]:
        v = np.zeros(DIM, dtype=np.float32)
        for w in _WORD.findall(text.lower()):
            if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
                w = w[:-1]  # crude plural folding: "gains" ~ "gain"
            v[zlib.crc32(w.encode()) % DIM] += 1.0
        n = np.linalg.norm(v)
        return (v / n if n else v).tolist()

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)
