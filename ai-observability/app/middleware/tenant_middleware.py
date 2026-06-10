"""Extract tenant/trace context from headers — enforce isolation."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.telemetry.context import TelemetryContext, new_trace_id, set_context


class TenantMiddleware(BaseHTTPMiddleware):
    SKIP = {"/health", "/metrics", "/openapi.json", "/docs", "/redoc", "/dashboard"}

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path.rstrip("/") or "/"
        if path.startswith("/ai-observability/"):
            path = path[len("/ai-observability") :] or "/"
        elif path == "/ai-observability":
            path = "/"

        if (
            path in self.SKIP
            or path.startswith("/docs")
            or path.endswith("/health")
            or path.endswith("/metrics")
            or path.endswith("/analytics/tenants")
        ):
            return await call_next(request)

        tenant_id = (
            request.headers.get("X-Tenant-ID")
            or request.headers.get("X-Tenant-Id")
            or request.query_params.get("tenant_id")
        )
        if not tenant_id:
            return JSONResponse(
                status_code=400,
                content={"detail": "X-Tenant-ID header required for tenant isolation"},
            )

        trace_id = request.headers.get("X-Trace-ID") or request.headers.get("X-Request-ID") or new_trace_id()
        ctx = TelemetryContext(
            tenant_id=str(tenant_id).strip(),
            trace_id=str(trace_id).strip(),
            user_id=request.headers.get("X-User-ID"),
            workflow_id=request.headers.get("X-Workflow-ID"),
            session_id=request.headers.get("X-Session-ID"),
            service="ai-observability",
        )
        set_context(ctx)
        response = await call_next(request)
        response.headers["X-Trace-ID"] = ctx.trace_id
        response.headers["X-Tenant-ID"] = ctx.tenant_id
        return response
