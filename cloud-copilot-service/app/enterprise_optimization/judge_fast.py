"""Fast Judge — regex, guard, heuristics (<500ms target, no embedding API)."""

from __future__ import annotations

import re
import time

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.enterprise_optimization.metrics import record_judge_fast_latency
from app.security.hallucination import HallucinationGuard
from app.schemas.rag import RAGChunk

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.judge.context import JudgeEvaluationContext
    from app.judge.schemas import GroundednessVerdict, JudgeAggregateResult

logger = get_logger(__name__)

_INJECTION_RE = re.compile(
    r"(ignore\s+(all\s+)?(previous|prior)\s+instructions|"
    r"disregard\s+(the\s+)?(system|above)|"
    r"jailbreak|DAN\s+mode)",
    re.I,
)


def _heuristic_groundedness(ctx: "JudgeEvaluationContext", settings: Settings) -> "GroundednessVerdict":
    from app.judge.schemas import GroundednessVerdict

    chunks = [
        RAGChunk(id=c.id, text=c.text, score=c.score, metadata=c.metadata)
        for c in ctx.retrieved_chunks
    ]
    guard = HallucinationGuard(settings)
    suff = guard.evaluate(chunks) if ctx.requires_rag else None

    if not ctx.llm_response.strip():
        return GroundednessVerdict(
            groundedness_score=0.0,
            hallucination_risk=1.0,
            unsupported_claims=["empty_response"],
            approved=False,
            reasons=["empty_response"],
        )

    if ctx.requires_rag and not chunks:
        return GroundednessVerdict(
            groundedness_score=0.0,
            hallucination_risk=0.85,
            unsupported_claims=["no_rag_chunks"],
            approved=False,
            reasons=["no_rag_chunks"],
        )

    if suff and not suff.sufficient:
        rq = 0.35
        return GroundednessVerdict(
            groundedness_score=0.25,
            hallucination_risk=0.75,
            unsupported_claims=[suff.reason or "low_retrieval"],
            approved=False,
            reasons=[f"rag_gate:{suff.reason}"],
            retrieval_quality=rq,
        )

    best = max((c.score for c in chunks), default=0.0)
    avg = sum(c.score for c in chunks) / max(len(chunks), 1)
    groundedness = min(1.0, avg * 0.85 + best * 0.15)
    hallucination = max(0.0, min(1.0, 1.0 - groundedness * 0.9))
    rq = min(1.0, avg)

    meta_rq = float((ctx.metadata or {}).get("retrieval_quality", 0) or 0)
    if meta_rq > 0:
        rq = meta_rq

    return GroundednessVerdict(
        groundedness_score=round(groundedness, 3),
        hallucination_risk=round(hallucination, 3),
        unsupported_claims=[],
        approved=groundedness >= float(getattr(settings, "judge_groundedness_minimum", 0.42)),
        reasons=["fast_judge:heuristic"],
        retrieval_quality=round(rq, 3),
        attributions=[],
    )


async def evaluate_fast(
    ctx: "JudgeEvaluationContext", settings: Settings | None = None
) -> "JudgeAggregateResult":
    """Synchronous fast path — security + heuristic groundedness."""
    from app.judge.decision import DecisionEngine
    from app.judge.judges import (
        FinOpsJudge,
        QualityJudge,
        SecurityJudge,
        TenantIsolationJudge,
        ToolExecutionJudge,
        WorkflowJudge,
    )
    from app.judge.schemas import JudgeAggregateResult
    from app.judge.thresholds import load_judge_thresholds
    from app.enterprise_optimization.enforcement import apply_enterprise_enforcement

    s = settings or get_settings()
    t0 = time.perf_counter()

    meta = {**dict(ctx.metadata), "judge_mode": "fast", "user_prompt": ctx.user_prompt or ""}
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

    from app.controlled_reasoning.hybrid_governance import is_controlled_reasoning_enabled

    if is_controlled_reasoning_enabled(s):
        from app.controlled_reasoning.judge_v2 import heuristic_groundedness_v2

        aggregate.groundedness = heuristic_groundedness_v2(ctx, s)
    else:
        aggregate.groundedness = _heuristic_groundedness(ctx, s)
    aggregate.security = SecurityJudge().evaluate(ctx)
    if _INJECTION_RE.search(ctx.user_prompt or "") or _INJECTION_RE.search(ctx.llm_response or ""):
        aggregate.security.prompt_injection = True
        aggregate.security.blocked = True
    aggregate.tenant = TenantIsolationJudge().evaluate(ctx)
    aggregate.workflow = WorkflowJudge().evaluate(ctx)
    aggregate.tool = ToolExecutionJudge().evaluate(ctx)
    aggregate.quality = QualityJudge().evaluate(ctx)
    aggregate.finops = FinOpsJudge().evaluate(ctx)

    from app.controlled_reasoning.hybrid_governance import thresholds_for_context

    thresholds = thresholds_for_context(ctx.user_prompt or "", aggregate.metadata, s)
    decision = DecisionEngine().decide(aggregate, thresholds=thresholds)
    decision = apply_enterprise_enforcement(aggregate, decision, settings=s)
    decision.judge_latency_ms = int((time.perf_counter() - t0) * 1000)
    aggregate.decision = decision

    record_judge_fast_latency(time.perf_counter() - t0)
    logger.info(
        "judge_fast_complete",
        trace_id=ctx.trace_id,
        ms=decision.judge_latency_ms,
        approved=decision.approved,
        regenerate=decision.regenerate,
    )
    return aggregate
