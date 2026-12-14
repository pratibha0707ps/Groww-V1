"""Phase 5 — find which scheme(s) a question is about.

Handles upper/lower case, extra or missing spaces ("midcap" / "mid cap"),
typos ("flexy cap", "midcpa", "taxsavr") and old names ("HDFC Equity Fund",
"HDFC Top 100", "Mid-Cap Opportunities").

Method: normalise the question, build 1–4 word n-grams, and compare each
n-gram (spaces removed) to every alias (spaces removed) with rapidfuzz.
Generic words like "hdfc", "fund", "direct", "growth" are ignored on their own.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from rapidfuzz import fuzz

from ..config import load_schemes

GENERIC = {
    "hdfc", "fund", "funds", "direct", "plan", "growth", "mutual", "mf", "the", "of", "scheme",
    "regular", "option", "idcw", "a", "an", "in", "for", "is", "what", "whats", "and", "or",
}
# Alias cores that are too generic to match without "hdfc" in front (e.g. "equity" alone).
AMBIGUOUS_CORES = {"equity"}

# Schemes / AMCs outside our corpus: used to say "not covered" instead of guessing.
OUT_OF_SCOPE = re.compile(
    r"\b(small\s?cap|multi\s?cap|large\s?(and|&)\s?mid\s?cap|balanced advantage|hybrid|index fund|"
    r"nifty 50 index fund|debt fund|liquid fund|gilt|focused fund|value fund|infrastructure fund|"
    r"defen[cs]e fund|pharma|banking (and|&) financial|children'?s fund|retirement|arbitrage|"
    r"sbi|icici|axis|nippon|kotak|mirae|parag parikh|ppfas|uti|quant|motilal|dsp|tata|aditya birla|"
    r"franklin|bandhan|canara|invesco|edelweiss|hsbc|sundaram|bluechip)\b",
    re.I,
)


def normalise(text: str) -> str:
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _joined(text: str) -> str:
    return text.replace(" ", "")


@dataclass(frozen=True)
class _Alias:
    scheme: str
    full: str      # alias without generic words but keeping "hdfc", spaces removed (e.g. "hdfcmidcap")
    core: str      # alias without generic words, spaces removed (e.g. "midcap")


@lru_cache(maxsize=1)
def _aliases() -> tuple[_Alias, ...]:
    out = []
    for s in load_schemes():
        names = set(s.aliases) | {s.display_name.lower()}
        for a in names:
            norm = normalise(a)
            full = _joined(" ".join(w for w in norm.split() if w not in GENERIC or w == "hdfc"))
            core = _joined(" ".join(w for w in norm.split() if w not in GENERIC))
            if core in AMBIGUOUS_CORES:
                core = ""  # only the full alias (with "hdfc") may match
            out.append(_Alias(s.key, full, core))
    return tuple(out)


def _threshold(alias: str) -> float:
    return 85.0 if len(alias) <= 5 else 80.0


def _ngrams(words: list[str], max_n: int = 4) -> list[tuple[int, str]]:
    """(start word position, n-gram) pairs, skipping n-grams made only of generic words."""
    grams = []
    for n in range(1, max_n + 1):
        for i in range(len(words) - n + 1):
            gram = words[i:i + n]
            if all(w in GENERIC for w in gram):
                continue
            grams.append((i, " ".join(gram)))
    return grams


def resolve_schemes(question: str) -> list[str]:
    """Scheme keys mentioned in the question, in order of first appearance."""
    words = normalise(question).split()
    if not words:
        return []
    first_pos: dict[str, int] = {}
    for pos, gram in _ngrams(words):
        g = _joined(" ".join(w for w in gram.split() if w not in GENERIC or w == "hdfc"))
        g_core = _joined(" ".join(w for w in gram.split() if w not in GENERIC))
        if not g_core:
            continue
        for alias in _aliases():
            candidates = [(g, alias.full)]
            if alias.core:
                candidates.append((g_core, alias.core))
            for text, target in candidates:
                if not target or abs(len(text) - len(target)) > 3:
                    continue
                if fuzz.ratio(text, target) >= _threshold(target):
                    first_pos[alias.scheme] = min(pos, first_pos.get(alias.scheme, pos))
    return sorted(first_pos, key=first_pos.get)


def mentions_out_of_scope(question: str) -> bool:
    return bool(OUT_OF_SCOPE.search(question))
