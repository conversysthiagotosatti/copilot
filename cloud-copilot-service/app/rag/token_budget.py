"""Token budget manager for RAG + prompt assembly."""

from __future__ import annotations

from app.prompts.optimizer import estimate_tokens, truncate_to_token_budget
from app.schemas.rag import RAGChunk


def score_chunk_relevance(chunk: RAGChunk) -> float:
    """Combine vector score with length penalty (prefer concise, high-score chunks)."""
    text_len = len(chunk.text or "")
    length_penalty = min(0.15, text_len / 20000)
    return max(0.0, chunk.score - length_penalty)


def apply_token_budget(
    chunks: list[RAGChunk],
    *,
    max_tokens: int,
    max_chunks: int,
) -> list[RAGChunk]:
    ranked = sorted(chunks, key=score_chunk_relevance, reverse=True)[:max_chunks]
    out: list[RAGChunk] = []
    used = 0
    for c in ranked:
        tokens = estimate_tokens(c.text)
        if used + tokens > max_tokens and out:
            break
        if used + tokens > max_tokens:
            trimmed = truncate_to_token_budget(c.text, max_tokens - used)
            out.append(RAGChunk(id=c.id, score=c.score, text=trimmed, metadata=c.metadata))
            break
        out.append(c)
        used += tokens
    return out
