"""Response contract shared by the pipeline (Phase 7), API (Phase 8) and UI (Phase 9)."""
from __future__ import annotations

from dataclasses import asdict, dataclass

# answer     — a fact from the sources (≤3 sentences, one link, last-updated date)
# refusal    — advice or performance question (educational / factsheet link)
# blocked    — personal data detected (no link, nothing processed)
# clarify    — need the scheme name (or a greeting / empty message)
# not_found  — sources don't contain it (link to the most relevant page)
# out_of_scope — scheme or AMC not covered
TYPES = ("answer", "refusal", "blocked", "clarify", "not_found", "out_of_scope")


@dataclass
class Response:
    type: str
    answer: str
    source: dict | None = None        # {"title": ..., "url": ...}
    last_updated: str | None = None   # date the cited source was loaded (answers only)
    scheme: str | None = None
    topic: str | None = None
    mode: str | None = None           # "llm" | "extractive" for answers

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def text(self) -> str:
        """Plain-text rendering (CLI, sample Q&A file)."""
        lines = [self.answer]
        if self.source:
            lines.append(f"Source: {self.source['url']}")
        if self.last_updated:
            lines.append(f"Last updated from sources: {self.last_updated}")
        return "\n".join(lines)
