"""Redis-backed rate limiting (stub with graceful degrade)."""

import time
from typing import Callable

import redis.asyncio as redis
from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.config.settings import Settings, get_settings
from app.config.logging import get_logger

logger = get_logger(__name__)
_redis_bypass_logged = False


def _client_key(request: Request, tenant_header: str | None) -> str:
    tid = getattr(request.state, "tenant_id", None)
    if tid:
        return f"tenant:{tid}"
    if tenant_header:
        return f"header:{tenant_header}"
    return f"ip:{request.client.host if request.client else 'unknown'}"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window counter in Redis; no-op if disabled or Redis unavailable."""

    def __init__(
        self,
        app,
        settings: Settings | None = None,
        redis_factory: Callable[[], redis.Redis] | None = None,
    ) -> None:
        super().__init__(app)
        self._settings = settings
        self._redis_factory = redis_factory
        self._redis: redis.Redis | None = None

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    async def _get_redis(self) -> redis.Redis | None:
        if self._redis is not None:
            return self._redis
        if self._redis_factory:
            self._redis = self._redis_factory()
            return self._redis
        try:
            self._redis = redis.from_url(
                self.settings.redis_url,
                encoding="utf-8",
                decode_responses=True,
            )
            return self._redis
        except Exception as exc:
            logger.warning("rate_limit_redis_unavailable", error=str(exc))
            return None

    async def dispatch(self, request: Request, call_next) -> Response:
        if not self.settings.rate_limit_enabled:
            return await call_next(request)

        path = request.url.path
        if (
            path.endswith("/health")
            or path.endswith("/metrics")
            or path.rstrip("/") == "/playground"
            or path.startswith("/static/")
        ):
            return await call_next(request)

        window = 60
        limit = max(1, self.settings.rate_limit_requests_per_minute)
        key_base = _client_key(request, request.headers.get("x-tenant-id"))
        bucket = f"rl:{key_base}:{int(time.time() // window)}"

        r = await self._get_redis()
        if r is None:
            return await call_next(request)

        try:
            pipe = r.pipeline()
            pipe.incr(bucket, 1)
            pipe.expire(bucket, window)
            count, _ = await pipe.execute()
            if int(count) > limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded",
                )
        except HTTPException:
            raise
        except Exception as exc:
            global _redis_bypass_logged
            if not _redis_bypass_logged:
                logger.warning("rate_limit_bypass", error=str(exc))
                _redis_bypass_logged = True

        return await call_next(request)
