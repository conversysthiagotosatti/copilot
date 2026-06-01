"""Fast Judge V2 — architecture-aware heuristic groundedness."""

from __future__ import annotations

from app.config.settings import Settings
from app.controlled_reasoning.classifier import classify_response_type
from app.controlled_reasoning.hallucination_tiers import classify_hallucination_tier, has_hard_ungrounded_claims
from app.controlled_reasoning.policies import get_policy
from app.controlled_reasoning.types import HallucinationTier
from app.judge.schemas import GroundednessVerdict
from app.schemas.rag import RAGChunk
from app.security.hallucination import HallucinationGuard

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.judge.context import JudgeEvaluationContext


def heuristic_groundedness_v2(
    ctx: "JudgeEvaluationContext",
    settings: Settings,
) -> GroundednessVerdict:
    """Partial grounding acceptance for architecture / sizing / recommendation."""
    chunks = [
        RAGChunk(id=c.id, text=c.text, score=c.score, metadata=c.metadata)
        for c in ctx.retrieved_chunks
    ]
    query = ctx.user_prompt or ""
    meta = dict(ctx.metadata or {})
    meta["user_prompt"] = query
    meta["llm_response"] = ctx.llm_response or ""
    meta["rag_chunk_count"] = len(chunks)
    rt = str(meta.get("response_type") or classify_response_type(query, metadata=meta))
    policy = get_policy(rt)

    if not ctx.llm_response.strip():
        return GroundednessVerdict(
            groundedness_score=0.0,
            hallucination_risk=1.0,
            unsupported_claims=["empty_response"],
            approved=False,
            reasons=["empty_response"],
        )

    if has_hard_ungrounded_claims(ctx.llm_response):
        return GroundednessVerdict(
            groundedness_score=0.2,
            hallucination_risk=0.95,
            unsupported_claims=["hard_ungrounded_claim"],
            approved=False,
            reasons=["controlled:hard_claim"],
        )

    tier = classify_hallucination_tier(ctx.llm_response, response_type=rt)
    if tier == HallucinationTier.high:
        return GroundednessVerdict(
            groundedness_score=0.15,
            hallucination_risk=0.9,
            unsupported_claims=["high_tier_hallucination"],
            approved=False,
            reasons=["controlled:hallucination_high"],
        )

    guard = HallucinationGuard(settings)
    suff = guard.evaluate(chunks) if ctx.requires_rag else None

    if ctx.requires_rag and not chunks and policy.strict_grounding:
        return GroundednessVerdict(
            groundedness_score=0.0,
            hallucination_risk=0.85,
            unsupported_claims=["no_rag_chunks"],
            approved=False,
            reasons=["no_rag_chunks"],
        )

    if policy.allow_reasoning and suff and not suff.sufficient and chunks:
        best = max((c.score for c in chunks), default=0.0)
        avg = sum(c.score for c in chunks) / max(len(chunks), 1)
        groundedness = max(0.48, min(1.0, avg * 0.75 + best * 0.2 + 0.08))
        hallucination = max(0.15, min(policy.hallucination_max, 1.0 - groundedness * 0.75))
        return GroundednessVerdict(
            groundedness_score=round(groundedness, 3),
            hallucination_risk=round(hallucination, 3),
            unsupported_claims=[],
            approved=groundedness >= policy.partial_grounding_min,
            reasons=["fast_judge_v2:partial_grounding"],
            retrieval_quality=round(min(1.0, avg), 3),
            attributions=[],
        )

    if suff and not suff.sufficient and policy.strict_grounding:
        return GroundednessVerdict(
            groundedness_score=0.25,
            hallucination_risk=0.75,
            unsupported_claims=[suff.reason or "low_retrieval"],
            approved=False,
            reasons=[f"rag_gate:{suff.reason}"],
            retrieval_quality=0.35,
        )

    best = max((c.score for c in chunks), default=0.0)
    avg = sum(c.score for c in chunks) / max(len(chunks), 1) if chunks else 0.0
    groundedness = min(1.0, avg * 0.85 + best * 0.15) if chunks else 0.55
    if policy.allow_reasoning and not chunks:
        groundedness = 0.52
    hallucination = max(0.0, min(1.0, 1.0 - groundedness * (0.85 if policy.allow_reasoning else 0.95)))

    meta_rq = float(meta.get("retrieval_quality", 0) or 0)
    rq = meta_rq if meta_rq > 0 else min(1.0, avg)

    return GroundednessVerdict(
        groundedness_score=round(groundedness, 3),
        hallucination_risk=round(hallucination, 3),
        unsupported_claims=[],
        approved=groundedness >= policy.groundedness_min,
        reasons=["fast_judge_v2:heuristic"],
        retrieval_quality=round(rq, 3),
        attributions=[],
    )
