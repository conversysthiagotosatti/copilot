"""Tenant RAG configuration cache (isolated per tenant/module/provider/env)."""

from __future__ import annotations

from typing import Any

from app.cache.performance_cache import cache_get_json, cache_set_json
from app.cache.retrieval.keys import CacheScope, tenant_config_key
from app.config.settings import Settings, get_settings


async def get_tenant_rag_config(
    scope: CacheScope,
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    key = tenant_config_key(scope)
    payload = await cache_get_json(key, settings=settings)
    return payload if isinstance(payload, dict) else None


async def set_tenant_rag_config(
    scope: CacheScope,
    config: dict[str, Any],
    *,
    ttl_seconds: int = 3600,
    settings: Settings | None = None,
) -> None:
    await cache_set_json(
        tenant_config_key(scope),
        config,
        ttl_seconds=ttl_seconds,
        settings=settings or get_settings(),
    )
