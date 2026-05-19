"""LLM execution observability."""

from __future__ import annotations

from app.costs.calculator import CostCalculator
from app.metrics.registry import metrics
from app.telemetry.envelope import TelemetryEnvelope, TelemetryEventType


class LlmObserver:
    def __init__(self, costs: CostCalculator | None = None) -> None:
        self._costs = costs or CostCalculator()

    def record_completion(
        self,
        *,
        tenant_id: str,
        trace_id: str,
        model: str,
        latency_ms: float,
        input_tokens: int,
        output_tokens: int,
        outcome: str = "success",
        hallucination: bool = False,
        refused: bool = False,
        fallback: bool = False,
        workflow_id: str | None = None,
        session_id: str | None = None,
    ) -> TelemetryEnvelope:
        model = (model or "unknown")[:64]
        metrics.llm_requests.labels(tenant_id=tenant_id, model=model, outcome=outcome).inc()
        metrics.llm_latency.labels(tenant_id=tenant_id, model=model).observe(latency_ms / 1000.0)
        metrics.llm_input_tokens.labels(tenant_id=tenant_id, model=model).inc(input_tokens)
        metrics.llm_output_tokens.labels(tenant_id=tenant_id, model=model).inc(output_tokens)
        if hallucination:
            metrics.hallucination.labels(tenant_id=tenant_id, model=model).inc()
        if refused:
            metrics.refusal_rate.labels(tenant_id=tenant_id, model=model).inc()
        if fallback:
            metrics.fallback_rate.labels(tenant_id=tenant_id, model=model).inc()
        if outcome != "success":
            metrics.llm_failures.labels(tenant_id=tenant_id, model=model, reason=outcome).inc()

        cost = self._costs.estimate_llm_cost(model, input_tokens, output_tokens)
        self._costs.record_tenant_cost(tenant_id, model, cost)

        return TelemetryEnvelope(
            event_type=TelemetryEventType.llm_execution_completed,
            tenant_id=tenant_id,
            trace_id=trace_id,
            workflow_id=workflow_id,
            session_id=session_id,
            payload={
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
                "latency_ms": latency_ms,
                "llm_latency_ms": latency_ms,
                "outcome": outcome,
                "hallucination": hallucination,
                "estimated_cost_usd": cost,
            },
        )
