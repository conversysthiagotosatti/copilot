"""Workflow orchestration observability."""

from __future__ import annotations

from app.metrics.registry import metrics
from app.telemetry.envelope import TelemetryEnvelope, TelemetryEventType


class WorkflowObserver:
    def record_workflow(
        self,
        *,
        tenant_id: str,
        trace_id: str,
        workflow_id: str,
        duration_ms: float,
        success: bool,
        failed_steps: int = 0,
        retries: int = 0,
    ) -> TelemetryEnvelope:
        outcome = "success" if success else "failure"
        metrics.workflow_duration.labels(
            tenant_id=tenant_id, workflow_id=workflow_id, outcome=outcome
        ).observe(duration_ms / 1000.0)

        event_type = (
            TelemetryEventType.workflow_completed if success else TelemetryEventType.workflow_failed
        )
        return TelemetryEnvelope(
            event_type=event_type,
            tenant_id=tenant_id,
            trace_id=trace_id,
            workflow_id=workflow_id,
            severity="info" if success else "error",
            payload={
                "duration_ms": duration_ms,
                "failed_steps": failed_steps,
                "retries": retries,
                "success": success,
            },
        )
