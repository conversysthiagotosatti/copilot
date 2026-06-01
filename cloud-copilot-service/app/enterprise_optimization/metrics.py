"""Prometheus metrics for enterprise runtime optimization."""

from __future__ import annotations

from typing import Any

from app.telemetry.metrics import metrics_registry


def record_optimization_stats(stats: dict[str, Any]) -> None:
    if not stats:
        return
    ratio = stats.get("compression_ratio") or stats.get("ratio")
    if ratio is not None:
        metrics_registry.runtime_context_compression_ratio.observe(
            max(0.0, min(1.0, float(ratio)))
        )
    dedup = stats.get("dedup_removed")
    chunks_in = stats.get("chunks_in")
    if dedup is not None and int(dedup) > 0:
        metrics_registry.runtime_semantic_dedup_removed.inc(int(dedup))
        if chunks_in and int(chunks_in) > 0:
            metrics_registry.runtime_semantic_dedup_ratio.observe(
                max(0.0, min(1.0, int(dedup) / int(chunks_in)))
            )
    tok_red = stats.get("token_reduction_ratio")
    if tok_red is not None:
        metrics_registry.runtime_token_reduction_ratio.observe(
            max(0.0, min(1.0, float(tok_red)))
        )
    if stats.get("retrieve_k"):
        metrics_registry.runtime_top_k_used.observe(float(stats["retrieve_k"]))
    if stats.get("llm_k"):
        metrics_registry.runtime_llm_k_used.observe(float(stats["llm_k"]))


def record_judge_fast_latency(seconds: float) -> None:
    metrics_registry.runtime_judge_fast_latency.observe(max(0.0, seconds))


def record_judge_async_scheduled() -> None:
    metrics_registry.runtime_judge_async_scheduled.inc()


def record_regeneration_event(reason: str = "grounding") -> None:
    metrics_registry.runtime_regeneration_events.labels(reason=reason[:32]).inc()


def record_retrieval_cache_result(*, hit: bool, layer: str = "exact") -> None:
    result = "hit" if hit else "miss"
    metrics_registry.runtime_retrieval_cache_ops.labels(layer=layer[:16], result=result).inc()


def record_embedding_cache_result(*, hit: bool) -> None:
    result = "hit" if hit else "miss"
    metrics_registry.runtime_embedding_cache_ops.labels(result=result).inc()


def record_judge_async_latency(seconds: float) -> None:
    metrics_registry.runtime_judge_async_latency.observe(max(0.0, seconds))
