"""Deep Judge on-demand — skip async deep path when fast path is sufficient."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.config.settings import Settings, get_settings
from app.runtime_performance.pipeline import is_performance_layer_enabled

if TYPE_CHECKING:
    from app.judge.context import JudgeEvaluationContext
    from app.judge.schemas import JudgeAggregateResult


def should_run_deep_judge(
    ctx: "JudgeEvaluationContext",
    fast_result: "JudgeAggregateResult",
    *,
    settings: Settings | None = None,
) -> bool:
    s = settings or get_settings()
    if not is_performance_layer_enabled(s):
        return True
    if not getattr(s, "runtime_perf_deep_judge_on_demand", True):
        return True

    meta = dict(ctx.metadata or {})
    if meta.get("force_deep_judge"):
        return True

    g = fast_result.groundedness
    d = fast_result.decision

    if d.blocked or d.regenerate:
        return True
    if g.hallucination_risk > float(getattr(s, "runtime_perf_deep_judge_hallucination_trigger", 0.35)):
        return True
    if g.groundedness_score < float(getattr(s, "runtime_perf_deep_judge_grounding_trigger", 0.55)):
        return True

    tier = str(meta.get("hallucination_tier", "")).lower()
    if tier == "high":
        return True

    response_type = str(meta.get("response_type") or "factual")
    pipeline_mode = str(meta.get("pipeline_mode") or "deep")

    if pipeline_mode == "fast" and d.approved and g.hallucination_risk < 0.3:
        return False

    if response_type == "factual" and d.approved:
        return g.groundedness_score < 0.8

    if response_type in ("architecture", "sizing", "recommendation"):
        confidence = str(meta.get("confidence_level") or "")
        if confidence in ("assumption", "partially_grounded") and g.groundedness_score < 0.6:
            return True
        if pipeline_mode == "fast" and d.approved:
            return False

    return pipeline_mode == "deep"
