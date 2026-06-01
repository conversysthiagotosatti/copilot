"""Prometheus metrics for runtime performance layer."""

from __future__ import annotations

from app.telemetry.metrics import metrics_registry


def record_pipeline_mode(mode: str) -> None:
    metrics_registry.runtime_perf_pipeline.labels(mode=(mode or "unknown")[:8]).inc()


def record_cache_hit(*, layer: str, hit: bool) -> None:
    metrics_registry.runtime_perf_cache_ops.labels(
        layer=layer[:16], result="hit" if hit else "miss"
    ).inc()


def record_context_reduction(ratio: float) -> None:
    metrics_registry.runtime_perf_context_reduction.observe(max(0.0, min(1.0, ratio)))


def record_semantic_processing(seconds: float) -> None:
    metrics_registry.runtime_perf_semantic_seconds.observe(max(0.0, seconds))


def record_regeneration_count() -> None:
    metrics_registry.runtime_perf_regeneration.inc()
