"""Strict RAG regeneration prompt when Judge detects low groundedness."""

from __future__ import annotations

RAG_STRICT_REGENERATION_SUFFIX = """
REGENERATION (strict RAG-only):
Answer ONLY using the RAG_CONTEXT blocks below.
Do not use external or prior knowledge.
If context is insufficient, say what is missing briefly; still suggest marketplace products from cesta/catálogo when present.
Never cite chunk numbers or [Chunk N] in the answer.
"""


def build_strict_rag_user_message(original_user: str, rag_context: str) -> str:
    return (
        f"{RAG_STRICT_REGENERATION_SUFFIX.strip()}\n\n"
        f"RAG_CONTEXT:\n{rag_context.strip()}\n\n"
        f"USER:\n{original_user.strip()}"
    )
