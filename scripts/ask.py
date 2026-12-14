"""Ask the assistant a question from the command line.

Usage:
    python scripts/ask.py "What is the exit load of hdfc midcap?"       # full answer (Phase 7)
    python scripts/ask.py --no-llm "..."                                 # extractive answer, no Groq call
    python scripts/ask.py --retrieve-only "exit load of hdfc midcap"    # Phase 5: ranked chunks
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mfbot.pipeline import Pipeline  # noqa: E402
from mfbot.retrieval import retrieve  # noqa: E402
from mfbot.retrieval.retriever import _rerank_score  # noqa: E402


def show_retrieval(question: str) -> None:
    r = retrieve(question)
    print(f"Question : {question}")
    print(f"Schemes  : {r.schemes or '-'}")
    print(f"Intent   : {r.intent.topic} {list(r.intent.topics)}{' (definition)' if r.intent.is_definition else ''}")
    print(f"Status   : {r.status}   best similarity: {r.best_score:.3f}")
    for i, h in enumerate(r.hits, 1):
        m = h.metadata
        print(f"\n#{i} {h.chunk_id}  sim={h.score:.3f}  rerank={_rerank_score(h, r.intent):.3f}  "
              f"[{m['topic']}{', official' if m['official'] else ''}]")
        print(f"   {h.text[:220]}")
        print(f"   {m['url']}")


def show_answer(question: str, use_llm: bool) -> None:
    resp = Pipeline(use_llm=use_llm).ask(question)
    print(f"Q: {question}")
    print(f"[{resp.type}{' / ' + resp.mode if resp.mode else ''}]")
    print(resp.text)


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 1
    question = " ".join(args)
    if "--retrieve-only" in argv:
        show_retrieval(question)
    else:
        show_answer(question, use_llm="--no-llm" not in argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
