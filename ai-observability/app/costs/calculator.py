"""FinOps cost estimation."""

from __future__ import annotations

from app.config.settings import get_settings
from app.metrics.registry import metrics


class CostCalculator:
    def estimate_llm_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        s = get_settings()
        m = (model or "").lower()
        if "gpt-4o" in m or "gpt-4" in m:
            in_rate = s.cost_gpt4o_input_per_1m
            out_rate = s.cost_gpt4o_output_per_1m
        else:
            in_rate = 0.15
            out_rate = 0.60
        return (input_tokens / 1_000_000) * in_rate + (output_tokens / 1_000_000) * out_rate

    def estimate_embedding_cost(self, tokens: int) -> float:
        s = get_settings()
        return (tokens / 1_000_000) * s.cost_embedding_per_1m

    def record_tenant_cost(self, tenant_id: str, model: str, cost_usd: float) -> None:
        if cost_usd <= 0:
            return
        metrics.token_cost.labels(tenant_id=tenant_id, model=model, kind="llm").inc(cost_usd)
        from app.metrics.registry import TENANT_COST_USD

        TENANT_COST_USD.labels(tenant_id=tenant_id).inc(cost_usd)
