"""Security hardening / compliance posture agent."""

from typing import Any

from app.agents.base import AgentContext, BaseAgent


class SecurityAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__("security")

    async def run(self, task: str, ctx: AgentContext) -> dict[str, Any]:
        return {
            "agent": self.name,
            "tenant_id": str(ctx.tenant_id),
            "summary": "Threat modeling, IAM, segmentação, criptografia e baseline CIS.",
            "task": task,
        }
