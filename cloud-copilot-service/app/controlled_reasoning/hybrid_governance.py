"""Hybrid grounding governance — type-aware thresholds and smart approval."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.config.settings import Settings, get_settings
from app.controlled_reasoning.classifier import classify_response_type
from app.controlled_reasoning.hallucination_tiers import (
    classify_hallucination_tier,
    has_hard_ungrounded_claims,
)
from app.controlled_reasoning.metrics import (
    record_architecture_reasoning_usage,
    record_confidence_label,
    record_governance_type,
    record_partial_grounding,
    record_reasoning_acceptance,
    record_strict_block,
)
from app.controlled_reasoning.policies import get_policy
from app.controlled_reasoning.types import ConfidenceLabel, HallucinationTier
if TYPE_CHECKING:
    from app.judge.thresholds import JudgeThresholds
    from app.judge.schemas import JudgeAggregateResult, JudgeDecision


def is_controlled_reasoning_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    return bool(getattr(s, "controlled_reasoning_enabled", True))


def resolve_response_type(query: str, metadata: dict | None) -> str:
    meta = dict(metadata or {})
    return str(meta.get("response_type") or classify_response_type(query, metadata=meta))


def thresholds_for_context(
    query: str,
    metadata: dict | None,
    settings: Settings | None = None,
) -> "JudgeThresholds":
    from app.judge.thresholds import load_judge_thresholds

    s = settings or get_settings()
    base = load_judge_thresholds(s)
    if not is_controlled_reasoning_enabled(s):
        return base
    rt = resolve_response_type(query, metadata)
    policy = get_policy(rt)
    record_governance_type(rt)
    return base.model_copy(
        update={
            "groundedness_minimum": policy.groundedness_min,
            "hallucination_maximum": policy.hallucination_max,
        }
    )


def confidence_label(
    *,
    groundedness: float,
    response_type: str,
    has_chunks: bool,
    tier: HallucinationTier,
) -> ConfidenceLabel:
    policy = get_policy(response_type)
    if tier == HallucinationTier.high:
        return "assumption"
    if groundedness >= 0.85 and has_chunks and policy.strict_grounding:
        return "fully_grounded"
    if groundedness >= policy.partial_grounding_min and has_chunks:
        return "partially_grounded"
    if response_type in ("architecture", "best_practice"):
        return "inferred_architecture"
    if response_type == "sizing":
        return "estimated_sizing"
    if policy.allow_reasoning:
        return "recommendation"
    return "assumption"


def apply_controlled_enforcement(
    result: "JudgeAggregateResult",
    decision: "JudgeDecision",
    *,
    settings: Settings | None = None,
) -> "JudgeDecision":
    """Overlay enterprise enforcement with architecture-aware smart approval."""
    s = settings or get_settings()
    if not is_controlled_reasoning_enabled(s):
        return decision

    meta = dict(result.metadata or {})
    query = str(meta.get("user_prompt") or meta.get("query") or "")
    rt = resolve_response_type(query, meta)
    policy = get_policy(rt)
    g = result.groundedness
    reply = str(meta.get("llm_response") or "")

    tier = classify_hallucination_tier(reply, response_type=rt)
    hard_claims = has_hard_ungrounded_claims(reply)
    label = confidence_label(
        groundedness=g.groundedness_score,
        response_type=rt,
        has_chunks=bool(meta.get("rag_chunk_count")),
        tier=tier,
    )
    record_confidence_label(label)

    block_reasons = [r for r in decision.block_reasons if not r.startswith("groundedness:")]
    blocked = decision.blocked
    approved = decision.approved
    regenerate = decision.regenerate

    meta.update(
        {
            "response_type": rt,
            "architecture_mode": rt in ("architecture", "sizing", "recommendation", "best_practice"),
            "hallucination_tier": tier.value,
            "confidence_level": label,
            "partial_grounding": label == "partially_grounded",
            "allow_reasoning": policy.allow_reasoning,
            "strict_grounding": policy.strict_grounding,
            "inferred_reasoning_used": policy.allow_reasoning and label != "fully_grounded",
            "retrieved_context_used": bool(meta.get("rag_chunk_count")),
        }
    )
    result.metadata = meta

    if hard_claims or tier == HallucinationTier.high:
        blocked = True
        approved = False
        regenerate = False
        block_reasons.append(f"controlled_hard_claim:{tier.value}")
        record_strict_block(rt)
        return decision.model_copy(
            update={
                "approved": approved,
                "blocked": blocked,
                "regenerate": regenerate,
                "block_reasons": block_reasons[:16],
            }
        )

    if policy.strict_grounding:
        if g.groundedness_score < policy.groundedness_min and meta.get("requires_rag"):
            if int(meta.get("regeneration_attempt", 0) or 0) < 1:
                regenerate = True
                blocked = False
                approved = False
            else:
                blocked = True
                approved = False
            record_strict_block(rt)
        elif g.hallucination_risk > policy.hallucination_max:
            blocked = True
            approved = False
            record_strict_block(rt)
    else:
        if g.groundedness_score >= policy.partial_grounding_min:
            blocked = False
            approved = True
            regenerate = False
            record_partial_grounding(rt)
            record_reasoning_acceptance(rt)
            if rt in ("architecture", "sizing", "recommendation", "best_practice"):
                record_architecture_reasoning_usage()
        elif g.groundedness_score >= policy.groundedness_min * 0.85 and policy.allow_reasoning:
            blocked = False
            approved = True
            regenerate = False
            record_reasoning_acceptance(rt)
        elif int(meta.get("regeneration_attempt", 0) or 0) < 1 and meta.get("requires_rag"):
            regenerate = True
            blocked = False
            approved = False
            block_reasons.append("controlled_regenerate:partial_grounding")
        else:
            blocked = True
            approved = False

        if g.hallucination_risk > policy.hallucination_max and tier != HallucinationTier.low:
            if tier == HallucinationTier.medium and policy.allow_reasoning:
                approved = approved and g.groundedness_score >= policy.partial_grounding_min
                blocked = not approved
            else:
                blocked = True
                approved = False

    return decision.model_copy(
        update={
            "approved": approved,
            "blocked": blocked,
            "regenerate": regenerate,
            "block_reasons": block_reasons[:16],
        }
    )
