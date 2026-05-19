"""Alerting rules engine (in-process; integrate with Grafana Alertmanager externally)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.logging.structured import get_logger

logger = get_logger(__name__)


class AlertSeverity(StrEnum):
    critical = "critical"
    high = "high"
    medium = "medium"


@dataclass(slots=True)
class Alert:
    severity: AlertSeverity
    name: str
    tenant_id: str
    trace_id: str | None
    message: str
    metadata: dict[str, Any]


class AlertEngine:
    """Evaluate telemetry signals and emit alerts."""

    CRITICAL_EVENTS = frozenset(
        {
            "hallucination_detected",
            "prompt_injection_detected",
            "tenant_violation",
            "workflow_loop",
            "runaway_token_usage",
        }
    )

    def evaluate(
        self,
        *,
        tenant_id: str,
        trace_id: str | None,
        event: str,
        payload: dict[str, Any],
    ) -> list[Alert]:
        alerts: list[Alert] = []

        if event in self.CRITICAL_EVENTS:
            alerts.append(
                Alert(
                    severity=AlertSeverity.critical,
                    name=event,
                    tenant_id=tenant_id,
                    trace_id=trace_id,
                    message=f"Critical AI event: {event}",
                    metadata=payload,
                )
            )

        if event == "rag.retrieval.completed":
            if payload.get("empty_retrievals"):
                alerts.append(
                    Alert(
                        severity=AlertSeverity.high,
                        name="rag_empty_retrieval",
                        tenant_id=tenant_id,
                        trace_id=trace_id,
                        message="RAG returned no chunks",
                        metadata=payload,
                    )
                )
            avg = float(payload.get("similarity_score_avg") or 1.0)
            if avg < 0.35:
                alerts.append(
                    Alert(
                        severity=AlertSeverity.medium,
                        name="degraded_similarity",
                        tenant_id=tenant_id,
                        trace_id=trace_id,
                        message=f"Low RAG similarity avg={avg}",
                        metadata=payload,
                    )
                )

        if event == "llm.execution.completed":
            tokens = int(payload.get("total_tokens") or 0)
            if tokens > 100_000:
                alerts.append(
                    Alert(
                        severity=AlertSeverity.critical,
                        name="runaway_token_usage",
                        tenant_id=tenant_id,
                        trace_id=trace_id,
                        message=f"Token spike: {tokens}",
                        metadata=payload,
                    )
                )
            latency = float(payload.get("latency_ms") or 0)
            if latency > 60_000:
                alerts.append(
                    Alert(
                        severity=AlertSeverity.high,
                        name="model_timeout_risk",
                        tenant_id=tenant_id,
                        trace_id=trace_id,
                        message=f"LLM latency {latency}ms",
                        metadata=payload,
                    )
                )

        for a in alerts:
            logger.warning("alert_fired", **a.__dict__)

        return alerts
