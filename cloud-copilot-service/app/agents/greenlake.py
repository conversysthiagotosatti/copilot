"""HPE GreenLake / hybrid cloud agent."""

from typing import Any

from app.agents.base import AgentContext, BaseAgent


class GreenlakeAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__("greenlake")

    async def run(self, task: str, ctx: AgentContext) -> dict[str, Any]:
        return {
            "agent": self.name,
            "tenant_id": str(ctx.tenant_id),
            "summary": "GreenLake services, bare metal, buffer, billing e integração on-prem.",
            "task": task,
        }
