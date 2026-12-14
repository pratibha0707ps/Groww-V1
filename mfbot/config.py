"""Settings and config loaders shared by every phase.

Settings come from environment variables (or a local `.env` file).
Source and scheme lists come from `config/sources.yaml` and `config/schemes.yaml`.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

try:  # python-dotenv is optional at runtime (Vercel injects env vars directly)
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
STORAGE_DIR = ROOT / "storage"

if load_dotenv is not None:
    load_dotenv(ROOT / ".env", override=False)

VALID_KINDS = {"groww_amc", "groww_scheme", "html", "pdf"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", "").strip())
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"))
    top_k: int = field(default_factory=lambda: _env_int("TOP_K", 8))
    context_chunks: int = field(default_factory=lambda: _env_int("CONTEXT_CHUNKS", 3))
    min_score: float = field(default_factory=lambda: _env_float("MIN_SCORE", 0.35))
    chroma_path: Path = field(
        default_factory=lambda: (ROOT / os.getenv("CHROMA_PATH", "storage/chroma")).resolve()
    )
    collection_name: str = "hdfc_mf_faq"
    raw_dir: Path = STORAGE_DIR / "raw"
    chunks_file: Path = STORAGE_DIR / "chunks.jsonl"
    model_dir: Path = STORAGE_DIR / "models" / "all-MiniLM-L6-v2"

    @property
    def has_llm(self) -> bool:
        return bool(self.groq_api_key) and not self.groq_api_key.startswith("your_")


settings = Settings()


@dataclass(frozen=True)
class Source:
    id: str
    title: str
    url: str
    publisher: str
    official: bool
    kind: str
    scheme: str


@dataclass(frozen=True)
class Scheme:
    key: str
    display_name: str
    aliases: tuple[str, ...]
    official_page: str
    factsheet: str
    groww_page: str


def _read_yaml(path: Path):
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=1)
def load_sources() -> tuple[Source, ...]:
    items = _read_yaml(CONFIG_DIR / "sources.yaml")
    sources = tuple(Source(**item) for item in items)
    ids = [s.id for s in sources]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate source ids in config/sources.yaml")
    for s in sources:
        if s.kind not in VALID_KINDS:
            raise ValueError(f"{s.id}: unknown kind '{s.kind}'")
    return sources


@lru_cache(maxsize=1)
def _schemes_file() -> dict:
    return _read_yaml(CONFIG_DIR / "schemes.yaml")


@lru_cache(maxsize=1)
def load_schemes() -> tuple[Scheme, ...]:
    return tuple(
        Scheme(**{**item, "aliases": tuple(a.lower() for a in item["aliases"])})
        for item in _schemes_file()["schemes"]
    )


def source_by_id(source_id: str) -> Source:
    for s in load_sources():
        if s.id == source_id:
            return s
    raise KeyError(source_id)


def scheme_by_key(key: str) -> Scheme:
    for s in load_schemes():
        if s.key == key:
            return s
    raise KeyError(key)


def education_source() -> Source:
    return source_by_id(_schemes_file()["education_link"])
