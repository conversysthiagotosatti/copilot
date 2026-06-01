"""Per response-type governance policies."""

from __future__ import annotations

from app.controlled_reasoning.types import GovernancePolicy, ResponseType

GOVERNANCE_POLICIES: dict[str, GovernancePolicy] = {
    "factual": GovernancePolicy(
        groundedness_min=0.85,
        hallucination_max=0.10,
        allow_reasoning=False,
        strict_grounding=True,
        partial_grounding_min=0.80,
    ),
    "architecture": GovernancePolicy(
        groundedness_min=0.45,
        hallucination_max=0.45,
        allow_reasoning=True,
        strict_grounding=False,
        partial_grounding_min=0.45,
    ),
    "sizing": GovernancePolicy(
        groundedness_min=0.50,
        hallucination_max=0.40,
        allow_reasoning=True,
        strict_grounding=False,
        partial_grounding_min=0.50,
    ),
    "recommendation": GovernancePolicy(
        groundedness_min=0.40,
        hallucination_max=0.50,
        allow_reasoning=True,
        strict_grounding=False,
        partial_grounding_min=0.40,
    ),
    "troubleshooting": GovernancePolicy(
        groundedness_min=0.55,
        hallucination_max=0.35,
        allow_reasoning=True,
        strict_grounding=False,
        partial_grounding_min=0.50,
    ),
    "operational": GovernancePolicy(
        groundedness_min=0.70,
        hallucination_max=0.25,
        allow_reasoning=False,
        strict_grounding=True,
        partial_grounding_min=0.65,
    ),
    "best_practice": GovernancePolicy(
        groundedness_min=0.42,
        hallucination_max=0.48,
        allow_reasoning=True,
        strict_grounding=False,
        partial_grounding_min=0.42,
    ),
}


def get_policy(response_type: str | None) -> GovernancePolicy:
    key = (response_type or "factual").lower()
    return GOVERNANCE_POLICIES.get(key, GOVERNANCE_POLICIES["factual"])
