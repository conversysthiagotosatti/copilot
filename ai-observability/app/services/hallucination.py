"""Hallucination detection framework (grounding-based heuristics)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.telemetry.envelope import TelemetryEnvelope, TelemetryEventType


@dataclass(slots=True)
class HallucinationScore:
    detected: bool
    score: float
    reasons: list[str]


class HallucinationAnalyzer:
    """
    Heuristic hallucination detector for copilot responses.
    Uses RAG grounding signals — not a separate ML model.
    """

    def analyze(
        self,
        *,
        tenant_id: str,
        trace_id: str,
        reply: str,
        rag_chunks_used: int,
        avg_similarity: float,
        gated_reason: str | None = None,
        citations: list[str] | None = None,
    ) -> HallucinationScore:
        reasons: list[str] = []
        score = 0.0

        if gated_reason in ("no_chunks", "low_score"):
            reasons.append(f"rag_gated:{gated_reason}")
            score += 0.3

        if rag_chunks_used == 0 and len((reply or "").strip()) > 200:
            reasons.append("long_reply_without_rag")
            score += 0.5

        if avg_similarity < 0.3 and rag_chunks_used > 0:
            reasons.append("low_similarity_with_chunks")
            score += 0.4

        if not citations and rag_chunks_used == 0 and "não há informação" not in (reply or "").lower():
            if len(reply or "") > 100:
                reasons.append("uncited_assertive_reply")
                score += 0.35

        detected = score >= 0.5
        return HallucinationScore(detected=detected, score=min(1.0, score), reasons=reasons)

    def to_envelope(
        self,
        result: HallucinationScore,
        *,
        tenant_id: str,
        trace_id: str,
        model: str,
        workflow_id: str | None = None,
    ) -> TelemetryEnvelope | None:
        if not result.detected:
            return None
        return TelemetryEnvelope(
            event_type=TelemetryEventType.hallucination_detected,
            tenant_id=tenant_id,
            trace_id=trace_id,
            workflow_id=workflow_id,
            severity="warning",
            payload={
                "score": result.score,
                "reasons": result.reasons,
                "model": model,
            },
        )
