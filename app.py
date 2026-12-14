"""Entrypoint for Vercel and local runs.

Vercel's zero-config FastAPI support looks for a top-level `app` in app.py.
Locally:  uvicorn app:app --reload --port 8000   ->  http://localhost:8000
"""
from mfbot.server import app

__all__ = ["app"]
