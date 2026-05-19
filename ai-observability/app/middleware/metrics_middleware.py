"""Prometheus HTTP metrics."""

from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.metrics.registry import metrics


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path == "/metrics":
            return await call_next(request)
        start = time.perf_counter()
        response = await call_next(request)
        path = request.url.path
        method = request.method
        metrics.http_requests.labels(method=method, path=path, status=str(response.status_code)).inc()
        metrics.http_latency.labels(method=method, path=path).observe(time.perf_counter() - start)
        return response
