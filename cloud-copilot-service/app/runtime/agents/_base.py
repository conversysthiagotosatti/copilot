"""Shared helpers for runtime agents."""

from __future__ import annotations

from uuid import UUID

from app.agents.base import AgentContext
from app.runtime.state import AgentRuntimeState


def runtime_context(state: AgentRuntimeState) -> AgentContext:
    return AgentContext(
        tenant_id=UUID(state["tenant_id"]),
        session_id=state.get("session_id", "runtime"),
        metadata={
            "user_id": state.get("user_id"),
            "workflow_id": state.get("workflow_id"),
            "trace_id": state.get("trace_id"),
        },
    )


def tenant_guard(state: AgentRuntimeState, resource_tenant: str) -> None:
    if str(state["tenant_id"]) != str(resource_tenant):
        raise PermissionError(
            f"Cross-tenant access denied: workflow={state['tenant_id']} resource={resource_tenant}"
        )
