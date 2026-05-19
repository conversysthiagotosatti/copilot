"""Request timing headers and slow-request logging."""

from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config.logging import get_logger
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)


class PerformanceMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - start
        path = request.url.path
        if path.endswith("/chat/completions") or path.endswith("/chat/completions/stream"):
            metrics_registry.chat_latency.observe(elapsed)
        elif "/rag/query" in path:
            metrics_registry.rag_query_latency.observe(elapsed)
        try:
            response.headers["X-Response-Time-Ms"] = str(int(elapsed * 1000))
        except (AttributeError, TypeError):
            pass
        if elapsed > 8.0:
            logger.warning(
                "slow_request",
                path=path,
                method=request.method,
                duration_ms=int(elapsed * 1000),
            )
        return response
