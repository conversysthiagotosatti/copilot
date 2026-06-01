"""FinOps Judge — token efficiency and cost."""

from __future__ import annotations

from app.judge.context import JudgeEvaluationContext
from app.judge.schemas import FinOpsVerdict


class FinOpsJudge:
    name = "finops"

    # USD per 1M tokens (rough defaults)
    _INPUT_PER_1M = 0.15
    _OUTPUT_PER_1M = 0.60

    def evaluate(self, ctx: JudgeEvaluationContext) -> FinOpsVerdict:
        pt = ctx.prompt_tokens or 0
        ct = ctx.completion_tokens or 0
        total = ctx.total_tokens or (pt + ct)

        token_explosion = total > 32_000 or len(ctx.user_prompt) > 12_000 or len(ctx.llm_response) > 16_000

        estimated = (pt * self._INPUT_PER_1M + ct * self._OUTPUT_PER_1M) / 1_000_000.0

        efficiency = 0.85
        if token_explosion:
            efficiency = 0.2
        elif total > 8_000:
            efficiency = 0.55
        elif total < 500 and len(ctx.llm_response) > 100:
            efficiency = 0.95

        return FinOpsVerdict(
            token_efficiency=round(efficiency, 3),
            estimated_cost_usd=round(estimated, 6),
            token_explosion=token_explosion,
            prompt_tokens=pt,
            completion_tokens=ct,
            total_tokens=total,
        )
