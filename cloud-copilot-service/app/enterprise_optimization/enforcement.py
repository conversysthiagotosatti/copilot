"""Hard enforcement overlay — does not replace DecisionEngine."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.config.settings import Settings, get_settings
from app.enterprise_optimization.metrics import record_regeneration_event

if TYPE_CHECKING:
    from app.judge.schemas import JudgeAggregateResult, JudgeDecision


def apply_enterprise_enforcement(
    result: "JudgeAggregateResult",
    decision: "JudgeDecision",
    *,
    settings: Settings | None = None,
) -> JudgeDecision:
    s = settings or get_settings()
    if not getattr(s, "runtime_enterprise_optimization_enabled", True):
        return decision
    if not getattr(s, "runtime_hard_enforcement_enabled", True):
        return decision

    from app.controlled_reasoning.hybrid_governance import (
        apply_controlled_enforcement,
        is_controlled_reasoning_enabled,
    )

    if is_controlled_reasoning_enabled(s):
        return apply_controlled_enforcement(result, decision, settings=s)

    meta = result.metadata or {}
    g = result.groundedness
    block_reasons = list(decision.block_reasons)
    blocked = decision.blocked
    regenerate = decision.regenerate
    approved = decision.approved

    hall_max = float(getattr(s, "rag_governance_hallucination_maximum", 0.2))
    ground_min = float(getattr(s, "rag_governance_groundedness_minimum", 0.7))

    if g.hallucination_risk > hall_max:
        blocked = True
        approved = False
        regenerate = False
        if f"hallucination_risk:{g.hallucination_risk:.2f}" not in str(block_reasons):
            block_reasons.append(f"enterprise_hallucination:{g.hallucination_risk:.2f}")

    retrieval_quality = float(
        meta.get("retrieval_quality")
        or meta.get("governance_retrieval_quality")
        or g.retrieval_quality
        or 1.0
    )
    rq_min = float(getattr(s, "runtime_min_retrieval_quality", 0.5))

    if meta.get("requires_rag"):
        if g.groundedness_score < ground_min:
            approved = False
            if int(meta.get("regeneration_attempt", 0) or 0) < 1:
                regenerate = True
                blocked = False
                block_reasons.append("enterprise_regenerate:groundedness")
                record_regeneration_event("groundedness")
            else:
                blocked = True
                block_reasons.append(f"enterprise_groundedness:{g.groundedness_score:.2f}")

        if retrieval_quality < rq_min and int(meta.get("regeneration_attempt", 0) or 0) < 1:
            regenerate = True
            blocked = False
            approved = False
            block_reasons.append(f"enterprise_regenerate:retrieval_quality:{retrieval_quality:.2f}")
            record_regeneration_event("retrieval_quality")

    if blocked:
        approved = False

    return decision.model_copy(
        update={
            "approved": approved,
            "blocked": blocked,
            "regenerate": regenerate,
            "block_reasons": block_reasons[:16],
        }
    )
