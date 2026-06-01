"""Enterprise runtime optimization — incremental layer over RAG, Judge, and governance."""

from app.enterprise_optimization.context_optimizer import compress_context, optimize_chunks_for_llm
from app.enterprise_optimization.query_expansion import expand_query_for_retrieval
from app.enterprise_optimization.top_k import resolve_enterprise_top_k

__all__ = [
    "compress_context",
    "expand_query_for_retrieval",
    "optimize_chunks_for_llm",
    "resolve_enterprise_top_k",
]


def apply_enterprise_enforcement(*args, **kwargs):
    from app.enterprise_optimization.enforcement import apply_enterprise_enforcement as _fn

    return _fn(*args, **kwargs)


def run_judge_with_async_deep(*args, **kwargs):
    from app.enterprise_optimization.judge_async import run_judge_with_async_deep as _fn

    return _fn(*args, **kwargs)
