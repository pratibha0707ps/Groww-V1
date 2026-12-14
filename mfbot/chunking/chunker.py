"""Phase 2 — Chunking.

Strategy: structure-aware chunks with a context header (architecture.md §4).

1. Fact chunks    — one small chunk per structured field, written as a sentence.
                    All fund managers go in ONE chunk so answers list every name.
2. Section chunks — one chunk per heading section; long sections are split on
                    paragraph, then sentence boundaries, with ~100 chars overlap.
3. Every chunk starts with "[<Scheme> | <Section> | <Publisher>]" so the
   embedding knows which scheme and source the text belongs to.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..config import load_schemes, settings
from ..loading.filters import mostly_numbers
from ..topics import FIELD_TOPICS, topic_for_section

MAX_CHARS = 800        # body text per chunk (header comes on top)
OVERLAP_CHARS = 100    # overlap carries the last whole sentence (up to ~200 chars)
MIN_CHARS = 40

SKIP_HEADINGS = {"key facts"}  # fully covered by fact chunks

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9₹(\"'])")


# ---------- labels ----------
def scheme_label(scheme_key: str, publisher: str) -> str:
    for s in load_schemes():
        if s.key == scheme_key:
            return s.display_name
    return {"SEBI": "SEBI", "AMFI": "AMFI"}.get(publisher, "HDFC Mutual Fund")


def header(scheme: str, section: str, publisher: str) -> str:
    return f"[{scheme} | {section} | {publisher}]"


# ---------- fact chunks ----------
def _join_names(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _inception_label(kind: str) -> str:
    # Scheme pages show the Direct Plan's start (2013); factsheets show the
    # scheme's original launch date. Say which one it is.
    return "Scheme inception date" if kind == "pdf" else "Direct Plan inception date"


def fact_sentence(field: str, value, scheme: str, kind: str) -> tuple[str, str] | None:
    """Return (section label, sentence) for a structured field, or None to skip."""
    if field == "fund_managers":
        names = [n for n in value if n]
        if not names:
            return None
        noun = "Fund manager" if len(names) == 1 else "Fund managers"
        return "Fund managers", f"{noun} of {scheme}: {_join_names(names)}."
    v = str(value).strip().rstrip(".")
    templates = {
        "expense_ratio": ("Expense ratio (TER)", f"Total expense ratio (TER) of {scheme} (Direct Plan): {v}."),
        "exit_load": ("Exit load", f"Exit load of {scheme}: {v}."),
        "entry_load": ("Entry load", f"Entry load of {scheme}: {v}."),
        "min_sip": ("Minimum SIP", f"Minimum SIP amount for {scheme}: {v}."),
        "min_lumpsum": ("Minimum lumpsum", f"Minimum lumpsum (one-time) investment for {scheme}: {v}."),
        "lock_in": ("Lock-in", f"Lock-in period of {scheme}: {v}."),
        "riskometer": ("Riskometer", f"Riskometer level of {scheme}: {v}."),
        "benchmark": ("Benchmark", f"Benchmark index of {scheme}: {v}."),
        "category": ("Category", f"Category of {scheme}: {v}."),
        "launch_date": ("Inception date", f"{_inception_label(kind)} of {scheme}: {v}."),
        "plans": ("Plans and options", f"Plans and options of {scheme}: {v}."),
        "stamp_duty": ("Stamp duty", f"Stamp duty on investment in {scheme}: {v}."),
    }
    return templates.get(field)


def fact_chunks(doc: dict) -> list[dict]:
    scheme = scheme_label(doc["scheme"], doc["publisher"])
    out = []
    for field, value in doc.get("fields", {}).items():
        if field not in FIELD_TOPICS:
            continue
        made = fact_sentence(field, value, scheme, doc["kind"])
        if not made:
            continue
        section, sentence = made
        out.append(_record(doc, f"{doc['id']}-f-{field}", header(scheme, section, doc["publisher"]),
                           sentence, FIELD_TOPICS[field], "fact", field))
    return out


# ---------- section chunks ----------
def split_text(text: str, max_chars: int = MAX_CHARS, overlap: int = OVERLAP_CHARS) -> list[str]:
    """Split on paragraphs, then sentences; carry ~`overlap` chars into the next piece."""
    if len(text) <= max_chars:
        return [text]
    units: list[str] = []
    for para in text.split("\n"):
        para = para.strip()
        if not para:
            continue
        if len(para) <= max_chars:
            units.append(para)
        else:
            units.extend(s.strip() for s in _SENT_SPLIT.split(para) if s.strip())

    pieces: list[str] = []
    current = ""
    for unit in units:
        if len(unit) > max_chars:  # a single huge sentence: hard-wrap on spaces
            for i in range(0, len(unit), max_chars - overlap):
                pieces.append(unit[i:i + max_chars])
            current = ""
            continue
        candidate = f"{current}\n{unit}" if current else unit
        if len(candidate) <= max_chars:
            current = candidate
        else:
            pieces.append(current)
            # overlap = the last whole sentence / list item (never a mid-sentence fragment)
            last_unit = current.split("\n")[-1]
            last_sentence = _SENT_SPLIT.split(last_unit)[-1]
            tail = last_sentence if len(last_sentence) <= 2 * overlap else ""
            current = f"{tail}\n{unit}" if tail and len(tail) + len(unit) + 1 <= max_chars else unit
    if current:
        pieces.append(current)
    return pieces


def section_chunks(doc: dict) -> list[dict]:
    scheme = scheme_label(doc["scheme"], doc["publisher"])
    out = []
    n = 0
    for sec in doc.get("sections", []):
        heading = sec["heading"].strip() or "Overview"
        if heading.lower() in SKIP_HEADINGS:
            continue
        topic = topic_for_section(heading, sec["text"])
        for part, piece in enumerate(split_text(sec["text"])):
            rec = _record(doc, f"{doc['id']}-s-{n}", header(scheme, heading[:80], doc["publisher"]),
                          piece, topic, "section", None)
            rec["part"] = part  # 0 = start of the section, 1+ = continuation
            out.append(rec)
            n += 1
    return out


# ---------- shared ----------
def _record(doc: dict, chunk_id: str, head: str, body: str, topic: str, ctype: str, field: str | None) -> dict:
    return {
        "chunk_id": chunk_id,
        "source_id": doc["id"],
        "text": f"{head} {body}",
        "body": body,
        "scheme": doc["scheme"],
        "topic": topic,
        "chunk_type": ctype,
        "field": field or "",
        "url": doc["url"],
        "title": doc["title"],
        "publisher": doc["publisher"],
        "official": bool(doc["official"]),
        "loaded_at": doc["loaded_at"],
        "part": 0,
    }


def _keep(chunk: dict) -> bool:
    body = chunk["body"]
    if len(body) < MIN_CHARS and chunk["chunk_type"] == "section":
        return False
    return not mostly_numbers(body)


def chunk_documents(docs: list[dict]) -> list[dict]:
    chunks: list[dict] = []
    seen: set[str] = set()
    for doc in docs:
        for ch in fact_chunks(doc) + section_chunks(doc):
            key = hashlib.md5(ch["text"].lower().encode()).hexdigest()
            if key in seen or not _keep(ch):
                continue
            seen.add(key)
            chunks.append(ch)
    return chunks


def write_chunks(chunks: list[dict], path: Path | None = None) -> Path:
    path = path or settings.chunks_file
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for ch in chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")
    return path


def read_chunks(path: Path | None = None) -> list[dict]:
    path = path or settings.chunks_file
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
