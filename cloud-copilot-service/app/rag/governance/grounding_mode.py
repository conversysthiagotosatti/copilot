"""Grounding-only mode when runtime quality signals are degraded."""

from __future__ import annotations

from dataclasses import dataclass

from app.config.settings import Settings


@dataclass(frozen=True, slots=True)
class GroundingModeState:
    active: bool
    reason: str | None = None


def evaluate_grounding_only_mode(
    *,
    groundedness: float | None = None,
    hallucination_risk: float | None = None,
    settings: Settings | None = None,
    force: bool = False,
) -> GroundingModeState:
    from app.config.settings import get_settings

    s = settings or get_settings()
    if force:
        return GroundingModeState(active=True, reason="forced_regeneration")
    if not getattr(s, "rag_governance_enabled", True):
        return GroundingModeState(active=False)
    if not getattr(s, "rag_grounding_only_mode_enabled", True):
        return GroundingModeState(active=False)

    g_min = float(getattr(s, "rag_governance_groundedness_trigger", 0.7))
    h_max = float(getattr(s, "rag_governance_hallucination_trigger", 0.2))

    if groundedness is not None and groundedness < g_min:
        return GroundingModeState(active=True, reason=f"groundedness<{g_min}")
    if hallucination_risk is not None and hallucination_risk > h_max:
        return GroundingModeState(active=True, reason=f"hallucination>{h_max}")
    return GroundingModeState(active=False)
