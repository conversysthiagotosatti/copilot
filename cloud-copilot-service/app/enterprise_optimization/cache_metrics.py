"""Bridge existing cache layers to enterprise runtime metrics."""

from __future__ import annotations

from app.config.settings import Settings, get_settings
from app.enterprise_optimization.metrics import (
    record_embedding_cache_result,
    record_retrieval_cache_result,
)


def record_retrieval_cache_hit(*, hit: bool, layer: str = "exact", settings: Settings | None = None) -> None:
    s = settings or get_settings()
    if not getattr(s, "runtime_enterprise_optimization_enabled", True):
        return
    record_retrieval_cache_result(hit=hit, layer=layer)


def record_embedding_cache_hit(*, hit: bool, settings: Settings | None = None) -> None:
    s = settings or get_settings()
    if not getattr(s, "runtime_enterprise_optimization_enabled", True):
        return
    record_embedding_cache_result(hit=hit)
