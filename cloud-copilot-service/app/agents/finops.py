"""FinOps / cost optimization agent."""

from typing import Any

from app.agents.base import AgentContext, BaseAgent


class FinopsAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__("finops")

    async def run(self, task: str, ctx: AgentContext) -> dict[str, Any]:
        return {
            "agent": self.name,
            "tenant_id": str(ctx.tenant_id),
            "summary": "Análise de custo, reservas, rightsizing e insights de chargeback.",
            "task": task,
        }
