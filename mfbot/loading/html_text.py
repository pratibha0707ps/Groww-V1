"""Phase 1 — Loading: generic HTML page -> sections of clean text.

Used for the official HDFC MF, AMFI and SEBI pages.
"""
from __future__ import annotations

import json

from bs4 import BeautifulSoup, NavigableString, Tag

from .filters import clean_text, drop_performance_lines, is_performance_heading, mostly_numbers

REMOVE_TAGS = ["script", "style", "noscript", "svg", "nav", "header", "footer", "form", "iframe", "button"]
HEADING_TAGS = {"h1", "h2", "h3", "h4"}
BLOCK_TAGS = {"p", "li", "td", "th", "dt", "dd", "summary", "figcaption", "blockquote", "span", "div", "a", "strong"}
MIN_VISIBLE_CHARS = 400


def _soup(html: str) -> BeautifulSoup:
    try:
        return BeautifulSoup(html, "lxml")
    except Exception:  # lxml missing
        return BeautifulSoup(html, "html.parser")


def page_title(html: str) -> str:
    soup = _soup(html)
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        return h1.get_text(" ", strip=True)
    return soup.title.get_text(strip=True) if soup.title else ""


def next_data(html: str) -> dict | None:
    """Return the Next.js page JSON (<script id="__NEXT_DATA__">) if present."""
    soup = _soup(html)
    tag = soup.find("script", id="__NEXT_DATA__")
    if not tag or not tag.string:
        return None
    try:
        return json.loads(tag.string)
    except json.JSONDecodeError:
        return None


def _own_text(el: Tag) -> str:
    """Text of a block element, without the text of nested block elements."""
    parts = []
    for child in el.children:
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif isinstance(child, Tag) and child.name not in BLOCK_TAGS | HEADING_TAGS:
            parts.append(child.get_text(" "))
    return " ".join(parts).strip()


def html_to_sections(html: str) -> list[dict]:
    """Split visible page text into [{heading, text}] using h1–h4 headings."""
    soup = _soup(html)
    for tag in soup(REMOVE_TAGS):
        tag.decompose()
    body = soup.body or soup

    sections: list[dict] = []
    heading = "Overview"
    buffer: list[str] = []
    seen: set[str] = set()

    def flush():
        text = clean_text("\n".join(buffer))
        text = drop_performance_lines(text)
        if text and not is_performance_heading(heading) and not mostly_numbers(text):
            sections.append({"heading": heading, "text": text})

    for el in body.find_all(True):
        if el.name in HEADING_TAGS:
            flush()
            heading = el.get_text(" ", strip=True)[:120] or heading
            buffer = []
        elif el.name in BLOCK_TAGS:
            txt = _own_text(el)
            txt = " ".join(txt.split())
            if len(txt) >= 2 and txt not in seen:
                seen.add(txt)
                buffer.append(txt)
    flush()
    return sections


def _json_strings(node, out: list[str], depth: int = 0) -> None:
    if depth > 25:
        return
    if isinstance(node, dict):
        for key, val in node.items():
            if any(bad in key.lower() for bad in ("return", "nav", "cagr", "performance", "stats", "chart")):
                continue
            _json_strings(val, out, depth + 1)
    elif isinstance(node, list):
        for val in node:
            _json_strings(val, out, depth + 1)
    elif isinstance(node, str):
        s = node.strip()
        if len(s) > 25 and " " in s and not s.startswith(("http", "/", "{", "<")):
            out.append(s)


def parse_html(html: str) -> dict:
    """Parse a generic page. Falls back to Next.js JSON text if the visible HTML is nearly empty."""
    sections = html_to_sections(html)
    if sum(len(s["text"]) for s in sections) < MIN_VISIBLE_CHARS:
        data = next_data(html)
        if data:
            strings: list[str] = []
            _json_strings(data.get("props", data), strings)
            text = drop_performance_lines(clean_text("\n".join(dict.fromkeys(strings))))
            if text:
                sections.append({"heading": "Page content", "text": text})
    return {"title": page_title(html), "fields": {}, "sections": sections}
