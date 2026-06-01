"""Dados estruturados do marketplace (cesta, saldo, VMs) via copilot-cloud-marketplace."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)

_CACHE_TTL_SEC = 45.0
_cache: dict[tuple[int, str], tuple[float, dict[str, Any]]] = {}


def _marketplace_context_url(settings: Settings) -> str:
    base = (settings.marketplace_base_url or "").strip().rstrip("/")
    if not base:
        return ""
    return f"{base}/api/v1/copilot/fastapi/cliente-context/"


async def fetch_marketplace_structured_context(
    cliente_id: int,
    *,
    module: str = "both",
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    """Cesta, saldo e VMs lidos do monólito/API no Django (8010)."""
    s = settings or get_settings()
    url = _marketplace_context_url(s)
    token = (
        s.marketplace_chat_persist_token.get_secret_value()
        if s.marketplace_chat_persist_token
        else ""
    )
    if not url or not token.strip():
        return None

    mod = (module or "both").strip().lower() or "both"
    key = (int(cliente_id), mod)
    now = time.monotonic()
    cached = _cache.get(key)
    if cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(
                url,
                params={"cliente_id": cliente_id, "module": mod},
                headers={"X-Copilot-Persist-Token": token.strip()},
            )
        if r.status_code >= 400:
            logger.warning(
                "marketplace_structured_context_http",
                status=r.status_code,
                cliente_id=cliente_id,
            )
            return None
        data = r.json()
        if isinstance(data, dict):
            _cache[key] = (now, data)
        return data if isinstance(data, dict) else None
    except Exception as exc:
        logger.warning(
            "marketplace_structured_context_error",
            error=str(exc),
            cliente_id=cliente_id,
        )
        return None


def clear_structured_context_cache(cliente_id: int, module: str = "both") -> None:
    """Invalida cache após alteração na cesta."""
    mod = (module or "both").strip().lower() or "both"
    _cache.pop((int(cliente_id), mod), None)
    _cache.pop((int(cliente_id), "both"), None)
