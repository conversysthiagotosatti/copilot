"""Enterprise runtime performance — fast/deep pipelines without removing governance."""

from app.runtime_performance.complexity import classify_complexity
from app.runtime_performance.pipeline import is_performance_layer_enabled, resolve_pipeline_plan

__all__ = [
    "classify_complexity",
    "is_performance_layer_enabled",
    "resolve_pipeline_plan",
]
