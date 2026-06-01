"""Controlled Enterprise Reasoning RAG — architecture-aware governance overlay."""

from app.controlled_reasoning.classifier import classify_response_type

__all__ = ["classify_response_type"]


def is_controlled_reasoning_enabled(settings=None):
    from app.controlled_reasoning.hybrid_governance import is_controlled_reasoning_enabled as _fn

    return _fn(settings)


def apply_controlled_enforcement(*args, **kwargs):
    from app.controlled_reasoning.hybrid_governance import apply_controlled_enforcement as _fn

    return _fn(*args, **kwargs)


def thresholds_for_context(*args, **kwargs):
    from app.controlled_reasoning.hybrid_governance import thresholds_for_context as _fn

    return _fn(*args, **kwargs)
