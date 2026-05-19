"""RAG observability."""

from __future__ import annotations

from typing import Any

from app.metrics.registry import metrics
from app.telemetry.envelope import TelemetryEnvelope, TelemetryEventType


class RagObserver:
    def record_retrieval(
        self,
        *,
        tenant_id: str,
        trace_id: str,
        collection: str,
        latency_ms: float,
        similarity_scores: list[float],
        empty: bool,
        workflow_id: str | None = None,
        session_id: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> TelemetryEnvelope:
        coll = collection or "default"
        metrics.rag_retrieval_latency.labels(tenant_id=tenant_id, collection=coll).observe(
            latency_ms / 1000.0
        )
        if empty:
            metrics.rag_empty.labels(tenant_id=tenant_id, collection=coll).inc()
        for score in similarity_scores:
            metrics.rag_similarity.labels(tenant_id=tenant_id, collection=coll).observe(score)

        avg = sum(similarity_scores) / len(similarity_scores) if similarity_scores else 0.0
        return TelemetryEnvelope(
            event_type=TelemetryEventType.rag_retrieval_completed,
            tenant_id=tenant_id,
            trace_id=trace_id,
            workflow_id=workflow_id,
            session_id=session_id,
            payload={
                "collection": coll,
                "retrieval_latency_ms": latency_ms,
                "similarity_score_avg": round(avg, 4),
                "empty_retrievals": 1 if empty else 0,
                "chunk_count": len(similarity_scores),
                **(extra or {}),
            },
        )
