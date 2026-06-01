"""Judge telemetry → observability + Prometheus."""

from __future__ import annotations

import httpx

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.judge.schemas import JudgeAggregateResult
from app.telemetry.metrics import metrics_registry
from app.utils.observability_reporter import resolve_observability_tenant_id

logger = get_logger(__name__)


async def record_judge_telemetry(
    result: JudgeAggregateResult,
    *,
    settings: Settings | None = None,
) -> None:
    s = settings or get_settings()
    d = result.decision
    latency_s = max(d.judge_latency_ms, 1) / 1000.0

    outcome = "approved" if d.approved and not d.blocked else ("blocked" if d.blocked else "escalated")
    metrics_registry.judge_executions.labels(
        tenant_id=result.tenant_id,
        outcome=outcome,
    ).inc()
    metrics_registry.judge_latency.labels(tenant_id=result.tenant_id).observe(latency_s)
    metrics_registry.judge_hallucination_risk.labels(tenant_id=result.tenant_id).observe(
        result.groundedness.hallucination_risk
    )
    metrics_registry.judge_groundedness.labels(tenant_id=result.tenant_id).observe(
        result.groundedness.groundedness_score
    )

    if not getattr(s, "observability_enabled", True):
        return
    base = (getattr(s, "observability_base_url", None) or "http://127.0.0.1:8030").rstrip("/")
    obs_tenant_id = resolve_observability_tenant_id(
        tenant_id=result.tenant_id,
        metadata=result.metadata,
        settings=s,
    )
    body = {
        "tenant_id": obs_tenant_id,
        "trace_id": result.trace_id,
        "event_type": (
            "judge.execution.blocked"
            if d.blocked
            else "judge.execution.completed"
        ),
        "service": "cloud-copilot",
        "severity": "info" if d.approved else "warning",
        "workflow_id": result.workflow_id,
        "session_id": result.session_id,
        "user_id": result.user_id,
        "payload": {
            "final_score": d.final_score,
            "approved": d.approved,
            "blocked": d.blocked,
            "escalated": d.escalated,
            "regenerate": d.regenerate,
            "risk_level": d.risk_level.value,
            "hallucination_risk": d.hallucination_risk,
            "groundedness_score": result.groundedness.groundedness_score,
            "supported_sentences": result.groundedness.supported_sentences,
            "unsupported_sentences": result.groundedness.unsupported_sentences,
            "unsupported_claims": result.groundedness.unsupported_claims[:8],
            "rag_usage_percent": result.groundedness.rag_usage_percent,
            "prior_knowledge_percent": result.groundedness.prior_knowledge_percent,
            "retrieval_quality": result.groundedness.retrieval_quality,
            "sentence_attributions": [
                a.model_dump() for a in result.groundedness.sentence_attributions[:8]
            ],
            "explainable_reasons": d.explainable_summary or result.groundedness.explainable_reasons,
            "latency_ms": d.judge_latency_ms,
            "block_reasons": d.block_reasons,
            "security_threats": result.security.threats,
            "tenant_violation": result.tenant.tenant_violation,
            "tool_safe": result.tool.tool_safe,
            "workflow_loop": result.workflow.loop_detected,
            "quality_score": result.quality.quality_score,
            "policy_compliance": d.policy_compliance,
            "preview": (
                f"score={d.final_score:.2f} ground={result.groundedness.groundedness_score:.2f} "
                f"halluc={d.hallucination_risk:.2f} rag={result.groundedness.rag_usage_percent:.0f}%"
                + (" BLOCKED" if d.blocked else "")
            ),
        },
    }
    headers = {
        "X-Tenant-ID": obs_tenant_id,
        "X-Trace-ID": result.trace_id,
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(f"{base}/api/v1/telemetry/ingest", json=body, headers=headers)
    except Exception as exc:
        logger.warning("judge_observability_failed", error=str(exc))
