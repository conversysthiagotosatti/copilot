"""Audit agent — compliance trail (delegates to repository in executor)."""

from __future__ import annotations

from app.runtime.state import AgentRuntimeState


class AuditAgent:
    name = "audit"

    async def run(self, state: AgentRuntimeState) -> dict:
        return {
            "workflow_id": state.get("workflow_id"),
            "tenant_id": state["tenant_id"],
            "trace_id": state.get("trace_id"),
            "status": state.get("status"),
            "blocked": state.get("blocked"),
            "approval_id": state.get("approval_id"),
            "agents_executed": [
                a
                for a in (
                    "intent",
                    "security",
                    "planner",
                    "rag" if state.get("requires_rag") else None,
                    "tools" if state.get("requires_tools") else None,
                    "validation",
                    "finops",
                    "observability",
                )
                if a
            ],
        }
