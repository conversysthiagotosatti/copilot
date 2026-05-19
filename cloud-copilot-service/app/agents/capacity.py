"""Capacity planning agent."""

from typing import Any

from app.agents.base import AgentContext, BaseAgent


class CapacityAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__("capacity")

    async def run(self, task: str, ctx: AgentContext) -> dict[str, Any]:
        return {
            "agent": self.name,
            "tenant_id": str(ctx.tenant_id),
            "summary": "Previsão de crescimento, headroom, limites de cluster e SLOs.",
            "task": task,
        }
