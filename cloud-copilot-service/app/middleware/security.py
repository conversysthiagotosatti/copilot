"""Basic prompt-injection and abuse heuristics (defense in depth)."""

import json
import re
from collections.abc import Iterable

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.config.logging import get_logger

logger = get_logger(__name__)

SUSPICIOUS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior)\s+instructions"),
    re.compile(r"(?i)you\s+are\s+now\s+(a\s+)?different"),
    re.compile(r"(?i)system\s*:\s*"),
    re.compile(r"(?i)override\s+(safety|policy|guardrails)"),
    re.compile(r"(?i)reveal\s+(your\s+)?(system\s+)?prompt"),
)

DISALLOWED_SUBSTRINGS: tuple[str, ...] = (
    "delete all",
    "drop table",
    "rm -rf",
    "format c:",
)


def _scan_texts(texts: Iterable[str]) -> str | None:
    for t in texts:
        if not t:
            continue
        lower = t.lower()
        for sub in DISALLOWED_SUBSTRINGS:
            if sub in lower:
                return sub
        for pat in SUSPICIOUS_PATTERNS:
            if pat.search(t):
                return pat.pattern
    return None


class SecurityMiddleware(BaseHTTPMiddleware):
    """Reject obvious injection patterns on mutating/chat endpoints."""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method not in {"POST", "PUT", "PATCH"}:
            return await call_next(request)

        path = request.url.path
        if not any(seg in path for seg in ("/chat", "/rag", "/terraform", "/provisioning")):
            return await call_next(request)

        try:
            raw = await request.body()
        except Exception:
            return await call_next(request)

        async def receive() -> dict:
            return {"type": "http.request", "body": raw, "more_body": False}

        request._receive = receive  # noqa: SLF001 — Starlette replaces body stream

        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            payload = {}

        texts: list[str] = []
        if isinstance(payload, dict):
            for key in ("message", "query", "text", "prompt"):
                v = payload.get(key)
                if isinstance(v, str):
                    texts.append(v)
            msgs = payload.get("messages")
            if isinstance(msgs, list):
                for m in msgs:
                    if isinstance(m, dict) and isinstance(m.get("content"), str):
                        texts.append(m["content"])

        hit = _scan_texts(texts)
        if hit:
            logger.warning("security_prompt_block", reason=hit, path=path)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conteúdo da requisição viola políticas de segurança básicas.",
            )

        return await call_next(request)
