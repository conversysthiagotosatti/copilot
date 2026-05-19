"""Tool execution observability."""

from __future__ import annotations

from app.metrics.registry import metrics
from app.telemetry.envelope import TelemetryEnvelope, TelemetryEventType


class ToolObserver:
    SUPPORTED_TOOLS = frozenset(
        {"terraform", "vmware", "proxmox", "kubernetes", "greenlake", "ansible", "generic"}
    )

    def record_execution(
        self,
        *,
        tenant_id: str,
        trace_id: str,
        tool: str,
        latency_ms: float,
        success: bool,
        workflow_id: str | None = None,
        error: str | None = None,
    ) -> TelemetryEnvelope:
        tool_name = tool if tool in self.SUPPORTED_TOOLS else "generic"
        outcome = "success" if success else "failure"
        metrics.tool_executions.labels(tenant_id=tenant_id, tool=tool_name, outcome=outcome).inc()
        metrics.tool_latency.labels(tenant_id=tenant_id, tool=tool_name).observe(latency_ms / 1000.0)

        event_type = (
            TelemetryEventType.tool_execution_completed
            if success
            else TelemetryEventType.tool_execution_failed
        )
        return TelemetryEnvelope(
            event_type=event_type,
            tenant_id=tenant_id,
            trace_id=trace_id,
            workflow_id=workflow_id,
            severity="info" if success else "error",
            payload={
                "tool": tool_name,
                "success_rate": 1.0 if success else 0.0,
                "avg_execution_ms": latency_ms,
                "error": error,
            },
        )
