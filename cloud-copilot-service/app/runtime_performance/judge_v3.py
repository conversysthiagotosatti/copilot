"""Fast Judge V3 — minimal judges for fast pipeline (<300ms target)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from app.config.settings import Settings, get_settings

if TYPE_CHECKING:
    from app.judge.context import JudgeEvaluationContext
    from app.judge.schemas import JudgeAggregateResult


async def evaluate_fast_v3(
    ctx: "JudgeEvaluationContext", settings: Settings | None = None
) -> "JudgeAggregateResult":
    """Security + tenant + lightweight groundedness only."""
    from app.enterprise_optimization.enforcement import apply_enterprise_enforcement
    from app.controlled_reasoning.hybrid_governance import thresholds_for_context
    from app.enterprise_optimization.judge_fast import _heuristic_groundedness, _INJECTION_RE
    from app.controlled_reasoning.hybrid_governance import is_controlled_reasoning_enabled
    from app.controlled_reasoning.judge_v2 import heuristic_groundedness_v2
    from app.judge.decision import DecisionEngine
    from app.judge.judges import SecurityJudge, TenantIsolationJudge
    from app.judge.schemas import JudgeAggregateResult
    from app.runtime_performance.metrics import record_semantic_processing

    s = settings or get_settings()
    t0 = time.perf_counter()

    meta = {**dict(ctx.metadata), "judge_mode": "fast_v3"}
    meta["user_prompt"] = ctx.user_prompt or ""
    meta["llm_response"] = ctx.llm_response or ""
    meta["rag_chunk_count"] = len(ctx.retrieved_chunks)

    aggregate = JudgeAggregateResult(
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        workflow_id=ctx.workflow_id,
        trace_id=ctx.trace_id,
        session_id=ctx.session_id,
        metadata=meta,
    )

    if is_controlled_reasoning_enabled(s):
        aggregate.groundedness = heuristic_groundedness_v2(ctx, s)
    else:
        aggregate.groundedness = _heuristic_groundedness(ctx, s)

    aggregate.security = SecurityJudge().evaluate(ctx)
    if _INJECTION_RE.search(ctx.user_prompt or "") or _INJECTION_RE.search(ctx.llm_response or ""):
        aggregate.security.prompt_injection = True
        aggregate.security.blocked = True
    aggregate.tenant = TenantIsolationJudge().evaluate(ctx)

    thresholds = thresholds_for_context(ctx.user_prompt or "", aggregate.metadata, s)
    decision = DecisionEngine().decide(aggregate, thresholds=thresholds)
    decision = apply_enterprise_enforcement(aggregate, decision, settings=s)
    decision.judge_latency_ms = int((time.perf_counter() - t0) * 1000)
    aggregate.decision = decision

    record_semantic_processing(time.perf_counter() - t0)
    return aggregate
