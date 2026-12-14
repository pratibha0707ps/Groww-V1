"""Phase 10 — estimate the Vercel function size before deploying.

Installs requirements.txt for Linux x86_64 / Python 3.12 (what Vercel runs) into a
temporary folder, adds the app files Vercel bundles, and compares the total with
Vercel's 500 MB Python limit.

Usage:
    python scripts/check_bundle_size.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT_MB = 500
TARGET_MB = 480  # leave headroom
APP_PATHS = ["app.py", "mfbot", "public", "config", "storage/chroma", "storage/models"]


def size_mb(path: Path) -> float:
    if path.is_file():
        return path.stat().st_size / 1e6
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e6


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        print("Installing requirements.txt for linux x86_64 / Python 3.12 (this takes a minute)...")
        cmd = [sys.executable, "-m", "pip", "install", "-q", "--target", tmp, "-r", str(ROOT / "requirements.txt"),
               "--only-binary=:all:", "--python-version", "3.12",
               "--platform", "manylinux_2_28_x86_64", "--platform", "manylinux2014_x86_64",
               "--platform", "manylinux_2_17_x86_64"]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stderr[-1500:])
            return 1
        packages = size_mb(Path(tmp))
        biggest = sorted(((size_mb(p), p.name) for p in Path(tmp).iterdir() if p.is_dir()), reverse=True)[:8]

    print(f"\n{'Runtime packages':<28} {packages:8.1f} MB")
    for mb, name in biggest:
        print(f"    {name:<24} {mb:8.1f} MB")
    app_total = 0.0
    for rel in APP_PATHS:
        p = ROOT / rel
        mb = size_mb(p) if p.exists() else 0.0
        app_total += mb
        note = "" if p.exists() else "   (missing)"
        print(f"{rel:<28} {mb:8.1f} MB{note}")
    total = packages + app_total
    print(f"{'-' * 40}\n{'TOTAL':<28} {total:8.1f} MB   (Vercel limit {LIMIT_MB} MB)")

    if not (ROOT / "storage/models/all-MiniLM-L6-v2/model.onnx").exists():
        print("\nNote: the embedding model isn't downloaded yet (~23 MB) - run scripts/download_model.py.")
    if not (ROOT / "storage/chroma/chroma.sqlite3").exists():
        print("Note: the index isn't built yet (a few MB) - run scripts/build_index.py.")
    if total > TARGET_MB:
        print(f"\nOver {TARGET_MB} MB: set VERCEL_SUPPORT_LARGE_FUNCTIONS=1 in Vercel, or deploy to Render / Hugging Face.")
        return 1
    print(f"\nOK - {LIMIT_MB - total:.0f} MB of headroom.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
