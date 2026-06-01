"""Agent execution observability (credit_agent, runtime LangGraph, etc.)."""

from __future__ import annotations

from app.metrics.registry import metrics
from app.telemetry.envelope import TelemetryEnvelope, TelemetryEventType


class AgentObserver:
    def record_execution(
        self,
        *,
        tenant_id: str,
        trace_id: str,
        agent: str,
        action: str,
        latency_ms: float,
        success: bool,
        service: str = "cloud-copilot",
        workflow_id: str | None = None,
        session_id: str | None = None,
        user_id: str | None = None,
        outcome: str | None = None,
        amount: float | None = None,
        cliente_id: int | None = None,
        reply_preview: str | None = None,
        error: str | None = None,
        metadata: dict | None = None,
    ) -> TelemetryEnvelope:
        agent_name = (agent or "unknown").strip()[:64] or "unknown"
        action_name = (action or "run").strip()[:64] or "run"
        outcome_val = outcome or ("success" if success else "failed")
        metrics.agent_executions.labels(
            tenant_id=tenant_id,
            agent=agent_name,
            outcome=outcome_val,
        ).inc()
        metrics.agent_latency.labels(tenant_id=tenant_id, agent=agent_name).observe(
            latency_ms / 1000.0
        )

        event_type = (
            TelemetryEventType.agent_execution_completed
            if success
            else TelemetryEventType.agent_execution_failed
        )
        payload: dict = {
            "agent": agent_name,
            "action": action_name,
            "latency_ms": latency_ms,
            "success": success,
            "outcome": outcome_val,
        }
        if amount is not None:
            payload["amount"] = amount
        if cliente_id is not None:
            payload["cliente_id"] = cliente_id
        if reply_preview:
            payload["reply_preview"] = (reply_preview or "")[:500]
        if error:
            payload["error"] = (error or "")[:500]
        if metadata:
            payload["metadata"] = metadata

        return TelemetryEnvelope(
            event_type=event_type,
            tenant_id=tenant_id,
            trace_id=trace_id,
            workflow_id=workflow_id,
            session_id=session_id,
            user_id=user_id,
            service=service,
            severity="info" if success else "error",
            payload=payload,
        )
