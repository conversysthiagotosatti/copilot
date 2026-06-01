"""Canonical telemetry event envelope."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class TelemetryEventType(StrEnum):
    ai_request_started = "ai.request.started"
    ai_request_completed = "ai.request.completed"
    rag_retrieval_completed = "rag.retrieval.completed"
    llm_execution_completed = "llm.execution.completed"
    tool_execution_completed = "tool.execution.completed"
    tool_execution_failed = "tool.execution.failed"
    agent_execution_completed = "agent.execution.completed"
    agent_execution_failed = "agent.execution.failed"
    judge_execution_completed = "judge.execution.completed"
    judge_execution_blocked = "judge.execution.blocked"
    workflow_started = "workflow.started"
    workflow_completed = "workflow.completed"
    workflow_failed = "workflow.failed"
    hallucination_detected = "hallucination.detected"
    prompt_injection_detected = "prompt.injection.detected"
    tenant_violation = "tenant.violation"
    security_event = "security.event"


class TelemetryEnvelope(BaseModel):
    event_type: TelemetryEventType
    tenant_id: str
    trace_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    user_id: str | None = None
    workflow_id: str | None = None
    session_id: str | None = None
    service: str = "cloud-copilot"
    severity: str = "info"
    payload: dict[str, Any] = Field(default_factory=dict)

    def log_fields(self) -> dict[str, Any]:
        base = {
            "event_type": self.event_type.value,
            "tenant_id": self.tenant_id,
            "user_id": self.user_id,
            "workflow_id": self.workflow_id,
            "trace_id": self.trace_id,
            "session_id": self.session_id,
            "service": self.service,
            "severity": self.severity,
            "timestamp": self.timestamp.isoformat(),
        }
        base.update(self.payload)
        return base
