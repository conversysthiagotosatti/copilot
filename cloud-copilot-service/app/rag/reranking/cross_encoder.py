"""Cross-encoder reranking (bge-reranker) with fallback to semantic rerank."""

from __future__ import annotations

import logging
from typing import Any

from app.config.settings import Settings, get_settings
from app.schemas.rag import RAGChunk

logger = logging.getLogger(__name__)

_CROSS_ENCODER = None


def _get_cross_encoder(model_name: str):
    global _CROSS_ENCODER
    if _CROSS_ENCODER is not None:
        return _CROSS_ENCODER
    try:
        from sentence_transformers import CrossEncoder

        _CROSS_ENCODER = CrossEncoder(model_name)
        return _CROSS_ENCODER
    except Exception as exc:
        logger.warning("cross_encoder_unavailable: %s", exc)
        return None


def cross_encoder_rerank(
    query: str,
    chunks: list[RAGChunk],
    *,
    settings: Settings | None = None,
    top_k: int | None = None,
    api_key: str | None = None,
) -> list[RAGChunk]:
    s = settings or get_settings()
    if not chunks:
        return chunks

    k = top_k or s.rag_llm_top_k
    model_name = getattr(s, "rag_cross_encoder_model", "BAAI/bge-reranker-base")

    if getattr(s, "rag_cross_encoder_rerank_enabled", False):
        encoder = _get_cross_encoder(model_name)
        if encoder is not None:
            pairs = [(query, c.text[:2000]) for c in chunks]
            try:
                scores = encoder.predict(pairs)
                ranked = sorted(
                    zip(chunks, scores),
                    key=lambda x: float(x[1]),
                    reverse=True,
                )
                out: list[RAGChunk] = []
                for chunk, score in ranked[:k]:
                    out.append(
                        RAGChunk(
                            id=chunk.id,
                            score=float(score),
                            text=chunk.text,
                            metadata={**chunk.metadata, "rerank_score": float(score)},
                        )
                    )
                return out
            except Exception as exc:
                logger.warning("cross_encoder_predict_failed: %s", exc)

    if s.rag_semantic_rerank_enabled:
        from app.rag.semantic_rerank import semantic_rerank_chunks_sync

        return semantic_rerank_chunks_sync(
            query,
            chunks,
            api_key=api_key,
            settings=s,
            top_k=k,
        )

    return chunks[:k]
