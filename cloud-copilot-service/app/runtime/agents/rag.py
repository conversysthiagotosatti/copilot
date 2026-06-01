"""RAG agent — Qdrant retrieval with tenant-scoped cache."""

from __future__ import annotations

from app.config.settings import get_settings
from app.runtime.agents._base import runtime_context, tenant_guard
from app.runtime.state import AgentRuntimeState
from uuid import UUID

from app.rag.retriever import RagRetriever


class RagRuntimeAgent:
    name = "rag"

    async def run(self, state: AgentRuntimeState) -> dict:
        tenant_guard(state, state["tenant_id"])
        settings = get_settings()
        retriever = RagRetriever(settings)
        ctx = runtime_context(state)
        query = state.get("task", "")
        top_k = (state.get("intent_result") or {}).get("rag_top_k_hint") or 5

        try:
            outcome = await retriever.retrieve(
                tenant_id=UUID(state["tenant_id"]),
                query=query,
                top_k=top_k,
            )
            raw = getattr(outcome, "chunks", None) or getattr(outcome, "documents", []) or []
            compressed = []
            for c in raw[:top_k]:
                if isinstance(c, dict):
                    compressed.append(
                        {
                            "text": str(c.get("text", c.get("content", "")))[:2000],
                            "source": c.get("source", c.get("metadata", {}).get("source", "")),
                            "score": c.get("score"),
                        }
                    )
                else:
                    compressed.append({"text": str(c)[:2000], "source": "", "score": None})
            return {
                "chunks": len(compressed),
                "context": compressed,
                "cache_hit": bool(getattr(outcome, "cache_hit", False)),
            }
        except Exception as exc:
            return {"chunks": 0, "context": [], "error": str(exc)[:200]}
