"""Phase 1 — Loading: download one URL.

Only the exact URL given is requested. Redirects are followed, but links
inside the page are never visited (no crawling).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}


@dataclass
class Fetched:
    url: str
    content: bytes
    content_type: str

    @property
    def is_pdf(self) -> bool:
        return "pdf" in self.content_type.lower() or self.content[:5] == b"%PDF-"

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


class FetchError(RuntimeError):
    pass


def fetch(url: str, timeout: float = 20.0, retries: int = 2) -> Fetched:
    """Download `url`, retrying on network errors and 5xx/429 responses."""
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with httpx.Client(headers=HEADERS, timeout=timeout, follow_redirects=True) as client:
                resp = client.get(url)
            if resp.status_code == 429 or resp.status_code >= 500:
                raise FetchError(f"HTTP {resp.status_code}")
            if resp.status_code >= 400:
                # 4xx (other than 429) won't fix itself; don't retry
                raise FetchError(f"HTTP {resp.status_code}")
            return Fetched(
                url=str(resp.url),
                content=resp.content,
                content_type=resp.headers.get("content-type", ""),
            )
        except (httpx.HTTPError, FetchError) as exc:
            last_error = exc
            if isinstance(exc, FetchError) and str(exc).startswith("HTTP 4") and "429" not in str(exc):
                break
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise FetchError(f"Could not fetch {url}: {last_error}")
