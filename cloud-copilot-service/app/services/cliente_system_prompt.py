"""Resolve system prompt from marketplace ParametroCliente (per cliente_id)."""

from __future__ import annotations

import time
from functools import lru_cache
from typing import Any

import httpx

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)

_CACHE_TTL_SEC = 60.0
_cache: dict[int, tuple[float, str]] = {}


def _marketplace_prompt_url(settings: Settings) -> str:
    base = (settings.marketplace_base_url or "").strip().rstrip("/")
    if not base:
        return ""
    return f"{base}/api/v1/copilot/fastapi/cliente-prompt/"


async def fetch_system_prompt_from_marketplace(
    cliente_id: int,
    *,
    settings: Settings | None = None,
) -> str | None:
    s = settings or get_settings()
    url = _marketplace_prompt_url(s)
    token = (
        s.marketplace_chat_persist_token.get_secret_value()
        if s.marketplace_chat_persist_token
        else ""
    )
    if not url or not token.strip():
        return None

    now = time.monotonic()
    cached = _cache.get(cliente_id)
    if cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(
                url,
                params={"cliente_id": cliente_id},
                headers={"X-Copilot-Persist-Token": token.strip()},
            )
        if r.status_code >= 400:
            logger.warning(
                "marketplace_system_prompt_http",
                status=r.status_code,
                cliente_id=cliente_id,
            )
            return None
        data: dict[str, Any] = r.json()
        prompt = (data.get("system_prompt") or "").strip()
        if prompt:
            _cache[cliente_id] = (now, prompt)
        return prompt or None
    except Exception as exc:
        logger.warning("marketplace_system_prompt_error", error=str(exc), cliente_id=cliente_id)
        return None


def invalidate_system_prompt_cache(cliente_id: int | None = None) -> None:
    if cliente_id is None:
        _cache.clear()
    else:
        _cache.pop(cliente_id, None)
