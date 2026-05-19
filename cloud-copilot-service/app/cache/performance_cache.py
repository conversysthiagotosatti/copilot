"""Redis-backed cache with in-memory fallback for RAG and config."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)

_MEMORY: dict[str, tuple[float, str]] = {}
_redis_client: Any | None = None
_redis_checked = False


def _redis(settings: Settings | None = None):
    global _redis_client, _redis_checked
    if _redis_checked:
        return _redis_client
    _redis_checked = True
    s = settings or get_settings()
    if not s.performance_cache_enabled:
        return None
    try:
        import redis.asyncio as redis

        _redis_client = redis.from_url(
            s.redis_url,
            decode_responses=True,
            max_connections=32,
            socket_connect_timeout=2,
            socket_timeout=2,
            health_check_interval=30,
        )
    except Exception as exc:
        logger.warning("redis_cache_unavailable", error=str(exc))
        _redis_client = None
    return _redis_client


def cache_key(prefix: str, *parts: str) -> str:
    raw = "|".join(parts)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return f"copilot:{prefix}:{digest}"


async def cache_get(key: str, settings: Settings | None = None) -> str | None:
    s = settings or get_settings()
    r = _redis(s)
    if r is not None:
        try:
            return await r.get(key)
        except Exception as exc:
            logger.debug("redis_get_failed", error=str(exc))
    entry = _MEMORY.get(key)
    if not entry:
        return None
    expires_at, value = entry
    if time.monotonic() > expires_at:
        _MEMORY.pop(key, None)
        return None
    return value


async def cache_set(
    key: str,
    value: str,
    *,
    ttl_seconds: int | None = None,
    settings: Settings | None = None,
) -> None:
    s = settings or get_settings()
    ttl = ttl_seconds if ttl_seconds is not None else s.rag_cache_ttl_seconds
    r = _redis(s)
    if r is not None:
        try:
            await r.set(key, value, ex=ttl)
            return
        except Exception as exc:
            logger.debug("redis_set_failed", error=str(exc))
    _MEMORY[key] = (time.monotonic() + ttl, value)


async def cache_get_json(key: str, settings: Settings | None = None) -> Any | None:
    raw = await cache_get(key, settings=settings)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


async def cache_set_json(
    key: str,
    payload: Any,
    *,
    ttl_seconds: int | None = None,
    settings: Settings | None = None,
) -> None:
    await cache_set(key, json.dumps(payload, default=str), ttl_seconds=ttl_seconds, settings=settings)


async def cache_delete(key: str, settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    r = _redis(s)
    if r is not None:
        try:
            return bool(await r.delete(key))
        except Exception as exc:
            logger.debug("redis_delete_failed", error=str(exc))
    return _MEMORY.pop(key, None) is not None


async def cache_delete_pattern(pattern: str, settings: Settings | None = None) -> int:
    """Delete keys matching pattern (Redis SCAN). Falls back to memory prefix purge."""
    s = settings or get_settings()
    deleted = 0
    r = _redis(s)
    if r is not None:
        try:
            async for key in r.scan_iter(match=pattern, count=200):
                await r.delete(key)
                deleted += 1
            return deleted
        except Exception as exc:
            logger.warning("redis_delete_pattern_failed", pattern=pattern, error=str(exc))

    prefix = pattern.rstrip("*")
    for k in list(_MEMORY.keys()):
        if k.startswith(prefix):
            _MEMORY.pop(k, None)
            deleted += 1
    return deleted


async def redis_ping(settings: Settings | None = None) -> bool:
    r = _redis(settings or get_settings())
    if r is None:
        return False
    try:
        return bool(await r.ping())
    except Exception:
        return False
