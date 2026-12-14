"""Phase 8 tests: FastAPI endpoints with the real corpus + stand-in embedder (no Groq)."""
import logging

import pytest
from fastapi.testclient import TestClient

import mfbot.server as api_module
from app import app
from mfbot.server import rate_limited
from mfbot.pipeline import Pipeline

RESPONSE_KEYS = {"type", "answer", "source", "last_updated", "scheme", "topic", "mode"}


@pytest.fixture()
def client(bow_retriever, low_threshold, monkeypatch):
    app.state.pipeline = Pipeline(retriever=bow_retriever, use_llm=False)
    api_module._hits.clear()
    yield TestClient(app)
    app.state.pipeline = None
    api_module._hits.clear()


def ask(client, q, ip="1.1.1.1"):
    return client.post("/api/chat", json={"question": q}, headers={"x-forwarded-for": ip})


def test_answer(client):
    r = ask(client, "What is the expense ratio of HDFC Flexi Cap Fund?")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == RESPONSE_KEYS
    assert body["type"] == "answer" and "0.74%" in body["answer"]
    assert body["source"]["url"].startswith("https://") and body["last_updated"] == "2026-12-14"


@pytest.mark.parametrize("q,kind,has_link", [
    ("Should I buy HDFC Flexi Cap now?", "refusal", True),
    ("What returns did HDFC Large Cap give?", "refusal", True),
    ("My PAN is ABCDE1234F", "blocked", False),
    ("What's the exit load?", "clarify", True),
    ("HDFC Small Cap exit load", "out_of_scope", True),
])
def test_response_types(client, q, kind, has_link):
    body = ask(client, q).json()
    assert body["type"] == kind
    assert (body["source"] is not None) == has_link


@pytest.mark.parametrize("payload", [{"question": ""}, {"question": "x" * 501}, {}, {"q": "hi"}])
def test_validation_errors_are_friendly(client, payload):
    r = client.post("/api/chat", json=payload)
    assert r.status_code == 422
    assert r.json()["type"] == "error" and "question" in r.json()["answer"]


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["chunks"] > 150
    assert body["model"] == "qwen/qwen3.8-27b"
    assert "llm_configured" in body


def test_meta(client):
    body = client.get("/api/meta").json()
    assert len(body["examples"]) == 3
    assert body["note"] == "Facts-only. No investment advice."
    assert len(body["schemes"]) == 4 and len(body["sources"]) == 19
    assert "No investment advice" in body["disclaimer"]


def test_rate_limit(client):
    codes = [ask(client, "hi", ip="9.9.9.9").status_code for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429
    assert ask(client, "hi", ip="8.8.8.8").status_code == 200  # other users unaffected


def test_rate_limit_window_expires():
    api_module._hits.clear()
    for _ in range(20):
        assert not rate_limited("5.5.5.5", now=100.0)
    assert rate_limited("5.5.5.5", now=100.0)
    assert not rate_limited("5.5.5.5", now=100.0 + 61)
    api_module._hits.clear()


def test_internal_error_is_generic(client, monkeypatch):
    def boom(_q):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr(app.state.pipeline, "ask", boom)
    r = ask(client, "What is the exit load of HDFC Mid Cap?")
    assert r.status_code == 500
    assert "secret" not in r.text and r.json()["type"] == "error"


def test_missing_index_gives_503(client, monkeypatch):
    from mfbot.embedding import ModelMissing

    def missing(_q):
        raise ModelMissing("model not found")
    monkeypatch.setattr(app.state.pipeline, "ask", missing)
    assert ask(client, "exit load of HDFC Mid Cap").status_code == 503


def test_questions_are_not_logged(client, caplog):
    caplog.set_level(logging.DEBUG)
    secret = "My PAN is ABCDE1234F and my phone is 9876543210"
    ask(client, secret)
    ask(client, "What is the exit load of HDFC Mid Cap Fund?")
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "ABCDE1234F" not in logged and "9876543210" not in logged and "exit load of HDFC" not in logged


def test_docs_available(client):
    assert client.get("/api/openapi.json").status_code == 200


def test_missing_index_reports_degraded_without_creating_one(monkeypatch, tmp_path):
    import dataclasses

    import mfbot.vectorstore.store as store_module
    from mfbot.config import settings
    from mfbot.vectorstore import IndexMissing, get_store
    empty = tmp_path / "no_index"
    monkeypatch.setattr(store_module, "settings", dataclasses.replace(settings, chroma_path=empty))
    monkeypatch.setattr(store_module, "_store", None)
    with pytest.raises(IndexMissing):
        get_store()
    assert not (empty / "chroma.sqlite3").exists()


# ---------- Phase 9: UI files served and safe ----------
def test_ui_served_at_root(client):
    r = client.get("/")
    assert r.status_code == 200 and "HDFC MF Facts" in r.text
    assert "Facts-only. No investment advice." in r.text          # note on the welcome screen
    assert 'id="disclaimer"' in r.text and 'id="examples"' in r.text
    for asset in ("/styles.css", "/app.js"):
        assert client.get(asset).status_code == 200


def test_ui_never_renders_server_text_as_html():
    js = open("public/app.js", encoding="utf-8").read()
    # the only innerHTML use is the static icon markup from the LABELS table
    assert js.count("innerHTML") == 1 and "label[1]" in js
    assert "localStorage" not in js and "sessionStorage" not in js   # nothing kept in the browser


# ---------- Phase 10: deployment files ----------
def test_vercel_entrypoint_and_config():
    import json
    import app as entry
    assert entry.app is app                               # Vercel loads `app` from app.py
    cfg = json.load(open("vercel.json", encoding="utf-8"))
    excl = cfg["functions"]["app.py"]["excludeFiles"]
    for folder in ("tests/**", "scripts/**", "storage/raw/**", "storage/snapshots/**"):
        assert folder in excl
    assert "storage/chroma" not in excl and "storage/models" not in excl   # needed at runtime
    assert open(".python-version").read().strip() == "3.12"


def test_env_example_has_no_real_key():
    text = open(".env.example", encoding="utf-8").read()
    assert "GROQ_API_KEY=your_groq_api_key_here" in text and "gsk_" not in text
    assert ".env" in open(".gitignore", encoding="utf-8").read().split()


def test_deliverables_exist():
    import os
    for f in ("docs/sources.md", "docs/sources.csv", "docs/sample_qa.md", "docs/disclaimer.md", "docs/deploy.md"):
        assert os.path.getsize(f) > 200, f
    readme = open("README.md", encoding="utf-8").read()
    for section in ("## Source list", "## Sample Q&A", "## Disclaimer", "## Known limits"):
        assert section in readme
    assert readme.count("| G") >= 5 and "Should I buy HDFC Flexi Cap now?" in readme
