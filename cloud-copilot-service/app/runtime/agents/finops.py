"""FinOps agent — token and infrastructure cost estimates."""

from __future__ import annotations

from app.agents.finops import FinopsAgent
from app.runtime.agents._base import runtime_context
from app.runtime.state import AgentRuntimeState


class FinOpsRuntimeAgent:
    name = "finops"

    async def run(self, state: AgentRuntimeState) -> dict:
        ctx = runtime_context(state)
        agent = FinopsAgent()
        estimate = await agent.run(state.get("task", ""), ctx)
        tokens_hint = len(state.get("task", "")) // 4
        return {
            "estimate": estimate,
            "estimated_tokens": tokens_hint,
            "recommendation": "use_retrieval_cache" if state.get("requires_rag") else "direct_llm",
        }
