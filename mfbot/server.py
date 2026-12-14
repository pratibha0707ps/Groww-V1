"""Phase 8 — HTTP API (FastAPI). Exposed to Vercel through the root `app.py` (zero-config FastAPI).

    POST /api/chat     {"question": "..."}  -> Response JSON (see mfbot/schemas.py)
    GET  /api/health   status, indexed chunks, model, whether Groq is configured
    GET  /api/meta     welcome text, example questions, schemes, disclaimer, sources

Privacy: request bodies (what users type) are never logged or stored.
Locally (`uvicorn app:app`) the chat UI in public/ is served at "/".
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from mfbot.config import load_sources, settings
from mfbot.content import DISCLAIMER, EXAMPLE_QUESTIONS, FACTS_ONLY_NOTE, WELCOME
from mfbot.pipeline import MAX_QUESTION_CHARS, Pipeline, scheme_names

RATE_LIMIT = 20          # requests
RATE_WINDOW = 60.0       # seconds, per client IP

app = FastAPI(title="HDFC MF Facts API", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")


# ---------- models ----------
class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=MAX_QUESTION_CHARS)


def error_body(message: str) -> dict:
    return {"type": "error", "answer": message, "source": None, "last_updated": None,
            "scheme": None, "topic": None, "mode": None}


# ---------- pipeline (created once per warm instance) ----------
_pipeline_lock = threading.Lock()


def get_pipeline() -> Pipeline:
    if getattr(app.state, "pipeline", None) is None:
        with _pipeline_lock:
            if getattr(app.state, "pipeline", None) is None:
                app.state.pipeline = Pipeline()
    return app.state.pipeline


# ---------- rate limit (in memory, per instance) ----------
_hits: dict[str, deque] = defaultdict(deque)
_hits_lock = threading.Lock()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limited(ip: str, now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    with _hits_lock:
        q = _hits[ip]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return True
        q.append(now)
        if len(_hits) > 10_000:  # keep memory bounded
            for key in [k for k, v in _hits.items() if not v]:
                del _hits[key]
        return False


# ---------- error handlers ----------
@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, _exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content=error_body(f"Please type a question between 1 and {MAX_QUESTION_CHARS} characters."),
    )


# ---------- routes ----------
@app.post("/api/chat")
def chat(body: ChatRequest, request: Request):
    if rate_limited(client_ip(request)):
        return JSONResponse(status_code=429,
                            content=error_body("Too many questions in a short time. Please wait a minute and try again."))
    try:
        response = get_pipeline().ask(body.question)
    except Exception as exc:  # never echo the question or internals back
        from mfbot.embedding import ModelMissing
        from mfbot.vectorstore import IndexMissing
        if isinstance(exc, (ModelMissing, IndexMissing)):
            return JSONResponse(status_code=503, content=error_body("The search index isn't ready yet. Please try again shortly."))
        return JSONResponse(status_code=500, content=error_body("Something went wrong. Please try again."))
    return response.to_dict()


@app.get("/api/health")
def health():
    info = {"status": "ok", "model": settings.groq_model, "llm_configured": settings.has_llm,
            "chunks": 0, "index_built_at": None}
    from mfbot.embedding import model_available
    from mfbot.vectorstore import index_exists
    info["embedding_model_present"] = model_available()
    pipeline = get_pipeline()
    injected = getattr(pipeline.retriever, "_store", None)  # an index already opened (or supplied in tests)
    if injected is None and not index_exists():
        info["status"] = "degraded"
        info["problem"] = "search index not built - run scripts/build_index.py"
        return info
    try:
        store = pipeline.retriever.store
        info["chunks"] = store.count()
        info["index_built_at"] = store.info().get("built_at")
        if info["chunks"] == 0:
            info["status"] = "degraded"
    except Exception:
        info["status"] = "degraded"
    return info


@app.get("/api/meta")
def meta():
    return {
        "welcome": WELCOME,
        "note": FACTS_ONLY_NOTE,
        "examples": EXAMPLE_QUESTIONS,
        "schemes": scheme_names(),
        "disclaimer": DISCLAIMER,
        "max_question_chars": MAX_QUESTION_CHARS,
        "sources": [{"id": s.id, "title": s.title, "url": s.url, "publisher": s.publisher} for s in load_sources()],
    }


# ---------- local UI (on Vercel, public/ is served as static files instead) ----------
_PUBLIC = ROOT / "public"
if _PUBLIC.is_dir():
    app.mount("/", StaticFiles(directory=str(_PUBLIC), html=True), name="ui")
