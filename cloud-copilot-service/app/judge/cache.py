"""Redis cache for judge results (optional)."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)

_memory: dict[str, tuple[float, dict[str, Any]]] = {}


def _cache_key(tenant_id: str, trace_id: str, suffix: str = "") -> str:
    raw = f"judge:{tenant_id}:{trace_id}:{suffix}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


async def get_cached_judge(tenant_id: str, trace_id: str) -> dict[str, Any] | None:
    s = get_settings()
    if not getattr(s, "judge_cache_enabled", True):
        return None
    key = _cache_key(tenant_id, trace_id)
    ttl = int(getattr(s, "judge_cache_ttl_seconds", 300))

    try:
        import redis.asyncio as redis

        url = getattr(s, "redis_url", None)
        if url:
            client = redis.from_url(str(url), decode_responses=True)
            raw = await client.get(f"copilot:judge:{key}")
            await client.aclose()
            if raw:
                return json.loads(raw)
    except Exception as exc:
        logger.debug("judge_redis_cache_miss", error=str(exc))

    entry = _memory.get(key)
    if entry and (time.monotonic() - entry[0]) < ttl:
        return entry[1]
    return None


async def set_cached_judge(tenant_id: str, trace_id: str, payload: dict[str, Any]) -> None:
    s = get_settings()
    if not getattr(s, "judge_cache_enabled", True):
        return
    key = _cache_key(tenant_id, trace_id)
    ttl = int(getattr(s, "judge_cache_ttl_seconds", 300))

    try:
        import redis.asyncio as redis

        url = getattr(s, "redis_url", None)
        if url:
            client = redis.from_url(str(url), decode_responses=True)
            await client.setex(f"copilot:judge:{key}", ttl, json.dumps(payload, default=str))
            await client.aclose()
            return
    except Exception as exc:
        logger.debug("judge_redis_cache_set_failed", error=str(exc))

    _memory[key] = (time.monotonic(), payload)
