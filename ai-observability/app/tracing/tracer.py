"""Custom distributed tracer (Jaeger export, no OpenTelemetry)."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from app.telemetry.context import TelemetryContext, get_context, set_context
from app.tracing.jaeger_exporter import export_spans, now_us


def _new_id() -> str:
    return uuid4().hex[:16]


@dataclass
class Span:
    trace_id: str
    span_id: str
    operation_name: str
    parent_span_id: str | None = None
    start_time_us: int = field(default_factory=now_us)
    duration_us: int = 0
    tags: dict[str, Any] = field(default_factory=dict)
    logs: list[dict[str, Any]] = field(default_factory=list)
    service: str = "ai-observability"

    def finish(self) -> dict[str, Any]:
        if self.duration_us <= 0:
            self.duration_us = max(1, now_us() - self.start_time_us)
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "operation_name": self.operation_name,
            "start_time_us": self.start_time_us,
            "duration_us": self.duration_us,
            "tags": self.tags,
            "logs": self.logs,
            "service": self.service,
        }


class Tracer:
    def __init__(self, service_name: str = "ai-observability") -> None:
        self.service_name = service_name
        self._pending: list[dict[str, Any]] = []

    def start_span(
        self,
        operation_name: str,
        *,
        parent: Span | None = None,
        tags: dict[str, Any] | None = None,
    ) -> Span:
        ctx = get_context()
        trace_id = parent.trace_id if parent else (ctx.trace_id if ctx else _new_id())
        span = Span(
            trace_id=trace_id,
            span_id=_new_id(),
            operation_name=operation_name,
            parent_span_id=parent.span_id if parent else (ctx.span_id if ctx else None),
            service=self.service_name,
            tags=dict(tags or {}),
        )
        if ctx:
            tenant = ctx.tenant_id
            span.tags.setdefault("tenant_id", tenant)
            if ctx.workflow_id:
                span.tags.setdefault("workflow_id", ctx.workflow_id)
            if ctx.user_id:
                span.tags.setdefault("user_id", ctx.user_id)
        return span

    async def finish_and_export(self, span: Span) -> None:
        data = span.finish()
        self._pending.append(data)
        if len(self._pending) >= 20:
            batch = self._pending[:]
            self._pending.clear()
            await export_spans(batch)

    @asynccontextmanager
    async def span(self, operation_name: str, **tags: Any):
        s = self.start_span(operation_name, tags=tags or None)
        try:
            yield s
        finally:
            await self.finish_and_export(s)


_tracer: Tracer | None = None


def get_tracer(service: str = "ai-observability") -> Tracer:
    global _tracer
    if _tracer is None:
        _tracer = Tracer(service)
    return _tracer
