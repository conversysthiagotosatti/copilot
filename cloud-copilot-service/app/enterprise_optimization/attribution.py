"""Source attribution footer for RAG context."""

from __future__ import annotations

from app.schemas.rag import RAGChunk


def build_attribution_footer(chunks: list[RAGChunk], *, max_sources: int = 5) -> str:
    if not chunks:
        return ""
    lines = ["", "---", "Fontes (RAG):"]
    for i, c in enumerate(chunks[:max_sources], 1):
        meta = c.metadata or {}
        src = (
            meta.get("governance_collection")
            or meta.get("logical_collection")
            or meta.get("document_type")
            or meta.get("source_type")
            or "knowledge"
        )
        title = meta.get("title") or meta.get("document_name") or meta.get("section") or ""
        score = f"{c.score:.2f}" if c.score else "—"
        line = f"[{i}] {src}"
        if title:
            line += f" — {str(title)[:80]}"
        line += f" (sim={score})"
        lines.append(line)
    return "\n".join(lines)
