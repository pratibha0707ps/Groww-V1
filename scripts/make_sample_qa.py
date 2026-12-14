"""Phase 10 — run the 10 sample questions and write docs/sample_qa.md.

Usage:
    python scripts/make_sample_qa.py              # real index + Groq (if GROQ_API_KEY is set)
    python scripts/make_sample_qa.py --no-llm     # real index, answers quoted from sources
    python scripts/make_sample_qa.py --stand-in   # no model/index needed: uses the snapshot
                                                  # corpus with a word-matching stand-in embedder
"""
from __future__ import annotations

import dataclasses
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from mfbot.config import settings  # noqa: E402
from mfbot.pipeline import Pipeline  # noqa: E402

QUESTIONS = [
    ("What is the expense ratio of HDFC Flexi Cap Fund?", "Expense ratio"),
    ("What is the exit load of hdfc midcap?", "Exit load (lower-case, no space)"),
    ("Minimum SIP for HDFC ELSS Tax Saver?", "Minimum SIP"),
    ("What is the ELSS lock-in period?", "Lock-in (no scheme name)"),
    ("Riskometer and benchmark of HDFC Large Cap Fund?", "Riskometer + benchmark"),
    ("Who are the fund managers of HDFC Mid Cap Fund?", "All fund managers"),
    ("How do I download my capital-gains statement?", "Statements"),
    ("Should I buy HDFC Flexi Cap now?", "Advice -> refusal"),
    ("What returns did HDFC Large Cap give last year?", "Returns -> factsheet link"),
    ("My PAN is ABCDE1234F, show my statement", "Personal data -> blocked"),
]


def stand_in_pipeline() -> Pipeline:
    from mfbot.chunking import chunk_documents
    from mfbot.loading import load_all, read_raw
    from mfbot.retrieval import Retriever
    from mfbot.retrieval import retriever as retriever_module
    from mfbot.vectorstore import VectorStore
    from tests.helpers import BowEmbedder

    retriever_module.settings = dataclasses.replace(settings, min_score=0.05)
    tmp = Path(tempfile.mkdtemp())
    load_all(from_snapshots=True, out_dir=tmp / "raw")
    chunks = chunk_documents(read_raw(tmp / "raw"))
    emb = BowEmbedder()
    store = VectorStore(path=tmp / "chroma", collection_name="sample_qa")
    store.rebuild(chunks, emb.embed_documents([c["text"] for c in chunks]))
    return Pipeline(retriever=Retriever(store=store, embedder=emb), use_llm=False)


def main(argv: list[str]) -> int:
    stand_in = "--stand-in" in argv
    use_llm = "--no-llm" not in argv and not stand_in
    pipeline = stand_in_pipeline() if stand_in else Pipeline(use_llm=use_llm)

    if stand_in:
        mode = ("Stand-in mode: snapshot corpus with a word-matching embedder, answers quoted from the source "
                "(no Groq). Regenerate after building the real index: `python scripts/make_sample_qa.py`.")
    elif use_llm and settings.has_llm:
        mode = f"Real index (all-MiniLM-L6-v2 + ChromaDB) with Groq `{settings.groq_model}`."
    else:
        mode = "Real index (all-MiniLM-L6-v2 + ChromaDB); answers quoted from the source (no Groq key / --no-llm)."

    out = [
        "# Sample Q&A",
        "",
        f"Generated {date.today().isoformat()} by `scripts/make_sample_qa.py`. {mode}",
        "",
        "| # | Checks | Type |",
        "|---|--------|------|",
    ]
    results = []
    for i, (q, checks) in enumerate(QUESTIONS, 1):
        r = pipeline.ask(q)
        results.append((i, q, checks, r))
        out.append(f"| {i} | {checks} | `{r.type}`{' / ' + r.mode if r.mode else ''} |")
    out.append("")
    for i, q, _checks, r in results:
        out += [f"### {i}. {q}", "", f"**{r.type}**{' (' + r.mode + ')' if r.mode else ''}", "", f"> {r.answer}", ""]
        if r.source:
            out.append(f"Source: [{r.source['title']}]({r.source['url']})  ")
        if r.last_updated:
            out.append(f"Last updated from sources: {r.last_updated}")
        out.append("")
    path = ROOT / "docs" / "sample_qa.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    from export_docs import replace_block  # same scripts/ folder
    readme = "\n".join(out[2:]).replace("### ", "#### ")
    replace_block("SAMPLE_QA", readme + "\n\nFull file: [`docs/sample_qa.md`](docs/sample_qa.md)")
    print(f"Wrote {path.relative_to(ROOT)}; updated README")
    for i, q, _c, r in results:
        print(f"{i:>2}. [{r.type}] {q}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
