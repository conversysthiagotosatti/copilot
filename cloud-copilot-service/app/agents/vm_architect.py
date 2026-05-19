"""VM & virtualization architecture agent."""

from typing import Any

from app.agents.base import AgentContext, BaseAgent


class VmArchitectAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__("vm_architect")

    async def run(self, task: str, ctx: AgentContext) -> dict[str, Any]:
        return {
            "agent": self.name,
            "tenant_id": str(ctx.tenant_id),
            "summary": "Raciocínio de arquitetura de VMs (sizing, clusters, HA).",
            "task": task,
        }
