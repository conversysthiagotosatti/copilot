"""Tool execution agent — sandboxed operational tools."""

from __future__ import annotations

import asyncio

from app.agents.capacity import CapacityAgent
from app.agents.finops import FinopsAgent
from app.agents.kubernetes import KubernetesAgent
from app.agents.machine_control import MachineControlAgent
from app.agents.terraform import TerraformAgent
from app.agents.vm_architect import VmArchitectAgent
from app.runtime.agents._base import runtime_context, tenant_guard
from app.runtime.state import AgentRuntimeState

_TOOL_MAP = {
    "terraform": TerraformAgent,
    "kubernetes": KubernetesAgent,
    "finops": FinopsAgent,
    "capacity": CapacityAgent,
    "vm_architect": VmArchitectAgent,
    "machine_control": MachineControlAgent,
    "operations": MachineControlAgent,
    "provisioning": MachineControlAgent,
}

_DESTRUCTIVE = frozenset({"terraform", "kubernetes"})


class ToolExecutionRuntimeAgent:
    name = "tools"

    async def run(self, state: AgentRuntimeState) -> dict:
        tenant_guard(state, state["tenant_id"])
        if state.get("awaiting_approval") and state.get("approval_status") != "approved":
            return {"skipped": True, "reason": "awaiting_approval"}

        intent = state.get("intent_result") or {}
        tools = intent.get("suggested_tools") or ["terraform"]
        ctx = runtime_context(state)
        task = state.get("task", "")

        async def _run_one(tool_name: str) -> dict:
            cls = _TOOL_MAP.get(tool_name)
            if not cls:
                return {"tool": tool_name, "status": "unknown_tool"}
            agent = cls()
            out = await agent.run(task, ctx)
            return {"tool": tool_name, "status": "ok", "output": out, "sandboxed": True}

        results = await asyncio.gather(*[_run_one(t) for t in tools[:4]])
        return {
            "results": list(results),
            "destructive": any(t in _DESTRUCTIVE for t in tools),
        }
