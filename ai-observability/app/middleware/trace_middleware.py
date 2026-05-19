"""HTTP request tracing middleware."""

from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.telemetry.context import get_context
from app.tracing.tracer import get_tracer


class TraceMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in ("/health", "/metrics"):
            return await call_next(request)
        tracer = get_tracer()
        span = tracer.start_span(f"HTTP {request.method} {request.url.path}")
        start = time.perf_counter()
        try:
            response = await call_next(request)
            span.tags["http.status_code"] = response.status_code
            return response
        except Exception as exc:
            span.tags["error"] = True
            span.tags["error.message"] = str(exc)[:500]
            raise
        finally:
            span.duration_us = int((time.perf_counter() - start) * 1_000_000)
            ctx = get_context()
            if ctx:
                ctx.span_id = span.span_id
            await tracer.finish_and_export(span)
