"""Serializable RAG composition snapshot for admin / audit."""

from __future__ import annotations

from typing import Any

from app.schemas.rag import RAGChunk

_CHUNK_PREVIEW_CHARS = 800
_CONTEXT_PREVIEW_CHARS = 2000
_MAX_CHUNKS = 24


def build_rag_composition_snapshot(
    *,
    use_rag: bool,
    rag_context: str,
    citations: list[str],
    chunks: list[RAGChunk],
    rag_stats: dict[str, Any] | None = None,
    rag_latency_ms: int | None = None,
    llm_latency_ms: int | None = None,
    judge: dict[str, Any] | None = None,
    gated_reason: str | None = None,
    regeneration_attempts: int = 0,
    intent: dict[str, Any] | None = None,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for i, c in enumerate(chunks[:_MAX_CHUNKS]):
        meta = c.metadata if isinstance(c.metadata, dict) else {}
        rows.append(
            {
                "index": i + 1,
                "id": c.id,
                "score": round(float(c.score), 4),
                "text_preview": (c.text or "")[:_CHUNK_PREVIEW_CHARS],
                "text_len": len(c.text or ""),
                "metadata": {
                    k: meta[k]
                    for k in ("document_id", "source", "title", "module", "collection")
                    if k in meta
                },
            }
        )
    ctx = (rag_context or "").strip()
    return {
        "version": 1,
        "use_rag": use_rag,
        "rag_context_chars": len(ctx),
        "rag_context_preview": ctx[:_CONTEXT_PREVIEW_CHARS],
        "citations": list(citations or [])[:32],
        "chunks": rows,
        "compression": dict(rag_stats or {}),
        "latency_ms": {"rag": rag_latency_ms, "llm": llm_latency_ms},
        "judge": judge,
        "gated_reason": gated_reason,
        "regeneration_attempts": regeneration_attempts,
        "intent": intent,
    }
