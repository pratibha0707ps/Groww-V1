"""Phase 7 — Groq client.

- model from GROQ_MODEL (default qwen/qwen3.8-27b), temperature 0, JSON mode
- Qwen models can "think" first: reasoning is hidden via `reasoning_format="hidden"`
  where supported, and any leftover <think>…</think> text is stripped
- if a parameter isn't supported by the model, the call is retried without it
- 15 s timeout, 1 retry; any failure raises LLMError so the caller can fall back
"""
from __future__ import annotations

import json
import re

from ..config import settings

_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
_JSON_OBJ = re.compile(r"\{.*\}", re.S)

# Tried in order: the first variant the model accepts is used.
PARAM_VARIANTS = [
    {"reasoning_format": "hidden", "response_format": {"type": "json_object"}},
    {"response_format": {"type": "json_object"}},
    {},
]


class LLMError(RuntimeError):
    pass


def parse_json_reply(text: str) -> dict:
    """Pull the JSON object out of a model reply (ignoring thinking text or code fences)."""
    text = _THINK.sub("", text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    m = _JSON_OBJ.search(text)
    if not m:
        raise LLMError("no JSON object in model reply")
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError as exc:
        raise LLMError(f"invalid JSON from model: {exc}") from exc
    if not isinstance(data, dict):
        raise LLMError("model reply is not a JSON object")
    return data


class GroqLLM:
    def __init__(self, api_key: str | None = None, model: str | None = None, timeout: float = 15.0):
        self.api_key = api_key if api_key is not None else settings.groq_api_key
        self.model = model or settings.groq_model
        self.timeout = timeout
        self._client = None
        self._variant: dict | None = None  # remembered once a variant works

    @property
    def available(self) -> bool:
        return bool(self.api_key) and not self.api_key.startswith("your_")

    def _client_(self):
        if self._client is None:
            from groq import Groq
            self._client = Groq(api_key=self.api_key, timeout=self.timeout, max_retries=1)
        return self._client

    def complete(self, system: str, user: str) -> str:
        if not self.available:
            raise LLMError("GROQ_API_KEY is not set")
        from groq import APIError, BadRequestError

        variants = [self._variant] if self._variant is not None else PARAM_VARIANTS
        last: Exception | None = None
        for extra in variants:
            try:
                resp = self._client_().chat.completions.create(
                    model=self.model,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                    temperature=0,
                    max_completion_tokens=400,
                    **extra,
                )
                self._variant = extra
                return resp.choices[0].message.content or ""
            except BadRequestError as exc:  # parameter not supported by this model: try the next variant
                last = exc
                continue
            except APIError as exc:
                raise LLMError(f"Groq API error: {type(exc).__name__}") from exc
            except Exception as exc:  # network etc.
                raise LLMError(f"Groq call failed: {type(exc).__name__}") from exc
        raise LLMError(f"Groq rejected the request: {last}")

    def answer_json(self, system: str, user: str) -> dict:
        return parse_json_reply(self.complete(system, user))


_llm: GroqLLM | None = None


def get_llm() -> GroqLLM:
    global _llm
    if _llm is None:
        _llm = GroqLLM()
    return _llm
