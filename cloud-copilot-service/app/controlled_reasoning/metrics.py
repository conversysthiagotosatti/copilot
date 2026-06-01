"""Prometheus metrics for Controlled Enterprise Reasoning RAG."""

from __future__ import annotations

from app.telemetry.metrics import metrics_registry


def record_governance_type(response_type: str) -> None:
    metrics_registry.controlled_governance_type.labels(type=(response_type or "factual")[:24]).inc()


def record_partial_grounding(response_type: str) -> None:
    metrics_registry.controlled_partial_grounding.labels(type=(response_type or "unknown")[:24]).inc()


def record_reasoning_acceptance(response_type: str) -> None:
    metrics_registry.controlled_reasoning_acceptance.labels(type=(response_type or "unknown")[:24]).inc()


def record_strict_block(response_type: str) -> None:
    metrics_registry.controlled_strict_blocks.labels(type=(response_type or "unknown")[:24]).inc()


def record_hybrid_block(response_type: str) -> None:
    metrics_registry.controlled_hybrid_blocks.labels(type=(response_type or "unknown")[:24]).inc()


def record_confidence_label(label: str) -> None:
    metrics_registry.controlled_confidence_distribution.labels(
        confidence=(label or "unknown")[:32]
    ).inc()


def record_architecture_reasoning_usage() -> None:
    metrics_registry.controlled_architecture_reasoning_usage.inc()


def record_inference_ratio(ratio: float) -> None:
    metrics_registry.controlled_inference_ratio.observe(max(0.0, min(1.0, ratio)))
