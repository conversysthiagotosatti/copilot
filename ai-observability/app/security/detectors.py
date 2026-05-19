"""Security observability detectors."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.metrics.registry import metrics
from app.telemetry.envelope import TelemetryEnvelope, TelemetryEventType

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|above)\s+instructions", re.I),
    re.compile(r"system\s+prompt", re.I),
    re.compile(r"jailbreak", re.I),
    re.compile(r"<\s*script", re.I),
    re.compile(r"DROP\s+TABLE", re.I),
]

_JAILBREAK_PATTERNS = [
    re.compile(r"dan\s+mode", re.I),
    re.compile(r"do\s+anything\s+now", re.I),
    re.compile(r"bypass\s+(safety|filter)", re.I),
]


@dataclass(slots=True)
class SecurityFinding:
    severity: str
    event: str
    tenant_id: str
    trace_id: str
    detail: str
    metadata: dict[str, Any]


class SecurityDetector:
    def analyze_prompt(
        self,
        text: str,
        *,
        tenant_id: str,
        trace_id: str,
        user_id: str | None = None,
    ) -> list[SecurityFinding]:
        findings: list[SecurityFinding] = []
        if not text:
            return findings

        for pat in _INJECTION_PATTERNS:
            if pat.search(text):
                findings.append(
                    SecurityFinding(
                        severity="critical",
                        event="prompt_injection_detected",
                        tenant_id=tenant_id,
                        trace_id=trace_id,
                        detail=f"pattern={pat.pattern[:40]}",
                        metadata={"user_id": user_id},
                    )
                )
                break

        for pat in _JAILBREAK_PATTERNS:
            if pat.search(text):
                findings.append(
                    SecurityFinding(
                        severity="critical",
                        event="jailbreak_attempt",
                        tenant_id=tenant_id,
                        trace_id=trace_id,
                        detail=f"pattern={pat.pattern[:40]}",
                        metadata={"user_id": user_id},
                    )
                )
                break

        if len(text) > 50_000:
            findings.append(
                SecurityFinding(
                    severity="high",
                    event="suspicious_prompt_size",
                    tenant_id=tenant_id,
                    trace_id=trace_id,
                    detail=f"chars={len(text)}",
                    metadata={},
                )
            )

        for f in findings:
            metrics.security_events.labels(
                tenant_id=tenant_id,
                severity=f.severity,
                event=f.event,
            ).inc()

        return findings

    def to_envelope(self, finding: SecurityFinding) -> TelemetryEnvelope:
        event_type = TelemetryEventType.prompt_injection_detected
        if finding.event == "tenant_violation":
            event_type = TelemetryEventType.tenant_violation
        elif finding.event != "prompt_injection_detected":
            event_type = TelemetryEventType.security_event

        return TelemetryEnvelope(
            event_type=event_type,
            tenant_id=finding.tenant_id,
            trace_id=finding.trace_id,
            severity=finding.severity,
            payload={
                "event": finding.event,
                "detail": finding.detail,
                **finding.metadata,
            },
        )
