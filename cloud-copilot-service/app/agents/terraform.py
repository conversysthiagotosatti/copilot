"""Terraform change planning agent."""

from typing import Any

from app.agents.base import AgentContext, BaseAgent


class TerraformAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__("terraform")

    async def run(self, task: str, ctx: AgentContext) -> dict[str, Any]:
        return {
            "agent": self.name,
            "tenant_id": str(ctx.tenant_id),
            "summary": "Planejamento/revisão Terraform alinhado a módulos e policy-as-code.",
            "task": task,
        }
