"""Redis-backed session and KV helpers for agent memory."""

from typing import Any

import json
import redis.asyncio as redis
from redis.exceptions import RedisError
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config.settings import Settings, get_settings


class RedisMemoryStore:
    def __init__(self, settings: Settings | None = None, client: redis.Redis | None = None):
        self._settings = settings
        self._client = client

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    async def _conn(self) -> redis.Redis:
        if self._client:
            return self._client
        return redis.from_url(self.settings.redis_url, encoding="utf-8", decode_responses=True)

    async def get_json(self, key: str) -> Any | None:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=0.2, min=0.2, max=2),
            retry=retry_if_exception_type(RedisError),
            reraise=True,
        ):
            with attempt:
                r = await self._conn()
                raw = await r.get(key)
                if raw is None:
                    return None
                return json.loads(raw)

    async def set_json(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        payload = json.dumps(value)
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=0.2, min=0.2, max=2),
            retry=retry_if_exception_type(RedisError),
            reraise=True,
        ):
            with attempt:
                r = await self._conn()
                if ttl_seconds:
                    await r.setex(key, ttl_seconds, payload)
                else:
                    await r.set(key, payload)
