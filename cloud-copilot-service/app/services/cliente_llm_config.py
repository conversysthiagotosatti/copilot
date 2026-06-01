"""Configuração LLM por cliente via marketplace ParametroCliente."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)

_CACHE_TTL_SEC = 60.0
_cache: dict[int, tuple[float, ClienteLlmOverrides | None]] = {}


@dataclass(frozen=True)
class ClienteLlmOverrides:
    cliente_id: int
    provider: str
    model: str
    version: str | None
    default_override: str | None
    intent_use_default: bool
    resolved_model: str
    source: str


def _marketplace_llm_config_url(settings: Settings) -> str:
    base = (settings.marketplace_base_url or "").strip().rstrip("/")
    if not base:
        return ""
    return f"{base}/api/v1/copilot/fastapi/cliente-llm-config/"


async def fetch_cliente_llm_config_from_marketplace(
    cliente_id: int,
    *,
    settings: Settings | None = None,
) -> ClienteLlmOverrides | None:
    s = settings or get_settings()
    url = _marketplace_llm_config_url(s)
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
                "marketplace_llm_config_http",
                status=r.status_code,
                cliente_id=cliente_id,
            )
            _cache[cliente_id] = (now, None)
            return None
        data: dict[str, Any] = r.json()
        from app.llm.model_resolver import resolve_litellm_model

        provider = str(data.get("provider") or "openai")
        model = str(data.get("model") or "gpt-4o-mini")
        version = (str(data.get("version")).strip() if data.get("version") else None) or None
        override = (
            (str(data.get("default_override")).strip() if data.get("default_override") else None)
            or None
        )
        resolved = (
            override
            if override
            else resolve_litellm_model(provider, model, version)
        )
        overrides = ClienteLlmOverrides(
            cliente_id=int(data.get("cliente_id") or cliente_id),
            provider=provider,
            model=model,
            version=version,
            default_override=override,
            intent_use_default=bool(data.get("intent_use_default", True)),
            resolved_model=resolved,
            source=str(data.get("source") or "parametro"),
        )
        _cache[cliente_id] = (now, overrides)
        return overrides
    except Exception as exc:
        logger.warning("marketplace_llm_config_error", error=str(exc), cliente_id=cliente_id)
        _cache[cliente_id] = (now, None)
        return None


def invalidate_cliente_llm_cache(cliente_id: int | None = None) -> None:
    if cliente_id is None:
        _cache.clear()
    else:
        _cache.pop(cliente_id, None)
