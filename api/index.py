"""Vercel's Python runtime looks for an ASGI-compatible `app` object in files
under /api. This file just re-exports the real FastAPI app so `vercel.json`
can route every request to it (see the rewrites rule there)."""
from app.main import app  # noqa: F401
