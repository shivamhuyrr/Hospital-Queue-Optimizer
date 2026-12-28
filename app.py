"""Root ASGI entrypoint for Vercel's FastAPI framework preset.

Local development can keep using `uvicorn api.main:app --reload`; Vercel looks for a
FastAPI `app` at the project root (app.py) and uses this re-export.
"""
from api.main import app

__all__ = ["app"]
