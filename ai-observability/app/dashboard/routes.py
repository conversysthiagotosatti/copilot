"""Serve the live observability dashboard."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()
_TEMPLATE = Path(__file__).resolve().parent / "live.html"


@router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
async def observability_dashboard():
    return HTMLResponse(_TEMPLATE.read_text(encoding="utf-8"))
