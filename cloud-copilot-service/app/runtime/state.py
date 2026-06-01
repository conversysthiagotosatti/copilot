"""LangGraph state for the enterprise agent runtime."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def _merge_telemetry(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(left or {})
    out.update(right or {})
    return out


class AgentRuntimeState(TypedDict, total=False):
    """Stateful workflow execution — tenant-scoped, never shared across tenants."""

    tenant_id: str
    user_id: str
    session_id: str
    workflow_id: str
    trace_id: str
    task: str

    messages: Annotated[list[dict[str, Any]], operator.add]
    context: Annotated[list[dict[str, Any]], operator.add]
    tool_results: Annotated[list[dict[str, Any]], operator.add]
    security_flags: Annotated[list[str], operator.add]
    artifacts: Annotated[list[dict[str, Any]], operator.add]

    execution_plan: list[dict[str, Any]]
    telemetry: Annotated[dict[str, Any], _merge_telemetry]

    intent_result: dict[str, Any]
    security_result: dict[str, Any]
    planner_result: dict[str, Any]
    rag_result: dict[str, Any]
    judge_result: dict[str, Any]
    validation_result: dict[str, Any]
    finops_result: dict[str, Any]
    audit_result: dict[str, Any]

    requires_rag: bool
    requires_tools: bool
    risk_level: str
    blocked: bool
    block_reason: str | None

    awaiting_approval: bool
    approval_id: str | None
    approval_status: str | None

    retry_count: int
    max_retries: int
    status: str
    response: str
    error: str | None
