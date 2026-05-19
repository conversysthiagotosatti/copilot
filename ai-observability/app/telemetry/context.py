"""Tenant-safe request context for telemetry (no cross-tenant leakage)."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4


@dataclass(slots=True)
class TelemetryContext:
    tenant_id: str
    trace_id: str
    user_id: str | None = None
    workflow_id: str | None = None
    session_id: str | None = None
    span_id: str | None = None
    parent_span_id: str | None = None
    service: str = "ai-observability"
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "user_id": self.user_id,
            "workflow_id": self.workflow_id,
            "trace_id": self.trace_id,
            "session_id": self.session_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "service": self.service,
        }


_ctx: ContextVar[TelemetryContext | None] = ContextVar("telemetry_ctx", default=None)


def new_trace_id() -> str:
    return uuid4().hex


def set_context(ctx: TelemetryContext) -> None:
    _ctx.set(ctx)


def get_context() -> TelemetryContext | None:
    return _ctx.get()


def require_context() -> TelemetryContext:
    ctx = get_context()
    if ctx is None:
        raise RuntimeError("TelemetryContext not set — tenant isolation violation risk")
    return ctx


def assert_tenant_access(requested_tenant: str) -> None:
    ctx = require_context()
    if str(ctx.tenant_id) != str(requested_tenant):
        raise PermissionError(f"Tenant isolation: context={ctx.tenant_id} requested={requested_tenant}")


def try_parse_uuid(value: str) -> str:
    try:
        return str(UUID(str(value).strip()))
    except ValueError:
        return str(value).strip()
