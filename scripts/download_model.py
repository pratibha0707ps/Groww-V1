"""Phase 3 — download the embedding model once (run on your laptop, needs internet).

Saves the quantized (int8) ONNX build of all-MiniLM-L6-v2 and its tokenizer to
storage/models/all-MiniLM-L6-v2/  ->  model.onnx (~23 MB) + tokenizer.json
Commit these files: the deployed app never downloads anything.

Usage:
    python scripts/download_model.py
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mfbot.config import settings  # noqa: E402

# Tried in order. Both are the same all-MiniLM-L6-v2 weights, int8-quantized.
MODEL_CANDIDATES = [
    ("Xenova/all-MiniLM-L6-v2", "onnx/model_quantized.onnx"),
    ("sentence-transformers/all-MiniLM-L6-v2", "onnx/model_quint8_avx2.onnx"),
]
TOKENIZER = ("sentence-transformers/all-MiniLM-L6-v2", "tokenizer.json")
MAX_MODEL_MB = 30


def _download(repo: str, filename: str) -> Path:
    from huggingface_hub import hf_hub_download
    return Path(hf_hub_download(repo_id=repo, filename=filename))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]


def main() -> int:
    out = settings.model_dir
    out.mkdir(parents=True, exist_ok=True)

    model_src = None
    for repo, filename in MODEL_CANDIDATES:
        try:
            model_src = _download(repo, filename)
            print(f"model:     {repo}/{filename}")
            break
        except Exception as exc:  # try the next candidate
            print(f"  could not get {repo}/{filename}: {exc}")
    if model_src is None:
        print("Could not download the model from Hugging Face.")
        return 1

    tok_src = _download(*TOKENIZER)
    print(f"tokenizer: {TOKENIZER[0]}/{TOKENIZER[1]}")

    shutil.copyfile(model_src, out / "model.onnx")
    shutil.copyfile(tok_src, out / "tokenizer.json")

    size_mb = (out / "model.onnx").stat().st_size / 1e6
    print(f"\nSaved to {out}")
    print(f"  model.onnx      {size_mb:6.1f} MB  sha256:{_sha256(out / 'model.onnx')}")
    print(f"  tokenizer.json  {(out / 'tokenizer.json').stat().st_size / 1e6:6.1f} MB")
    if size_mb > MAX_MODEL_MB:
        print(f"WARNING: model is larger than {MAX_MODEL_MB} MB - is it the quantized build?")
        return 1

    # quick self-check
    from mfbot.embedding import Embedder
    emb = Embedder(out)
    v = emb.embed_query("exit load of HDFC Mid Cap Fund")
    print(f"\nSelf-check: vector length {len(v)} (expected 384)")
    return 0 if len(v) == 384 else 1


if __name__ == "__main__":
    raise SystemExit(main())
