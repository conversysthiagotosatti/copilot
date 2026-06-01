"""Telemetria de nós do runtime LangGraph para o AI Observability."""

from __future__ import annotations

import time
import uuid
from typing import Any

from app.config.settings import get_settings
from app.runtime.state import AgentRuntimeState
from app.utils.observability_reporter import report_agent_execution


def _action_from_result(result: dict[str, Any]) -> str:
    for key in ("intent", "status", "event"):
        val = result.get(key)
        if val:
            return str(val)[:64]
    if "compliant" in result:
        return "compliant" if result.get("compliant") else "non_compliant"
    if result.get("blocked"):
        return "blocked"
    return "run"


async def report_runtime_agent_node(
    *,
    agent_name: str,
    state: AgentRuntimeState,
    result: dict[str, Any],
    started_at: float,
    success: bool = True,
    error: str | None = None,
) -> None:
    settings = get_settings()
    if not settings.observability_enabled:
        return
    latency_ms = int((time.perf_counter() - started_at) * 1000)
    trace_id = state.get("trace_id") or f"runtime-{uuid.uuid4().hex[:12]}"
    meta: dict[str, Any] = {}
    if result.get("blocked") is not None:
        meta["blocked"] = result.get("blocked")
    if result.get("risk"):
        meta["risk"] = result.get("risk")
    if result.get("flags"):
        meta["flags"] = result.get("flags")[:8] if isinstance(result.get("flags"), list) else result.get("flags")

    await report_agent_execution(
        tenant_id=str(state["tenant_id"]),
        trace_id=str(trace_id),
        agent=agent_name,
        action=_action_from_result(result),
        latency_ms=latency_ms,
        success=success,
        service="cloud-copilot-runtime",
        workflow_id=state.get("workflow_id"),
        session_id=state.get("session_id"),
        outcome=str(state.get("status") or ("success" if success else "failed")),
        metadata=meta or None,
        error=error,
        settings=settings,
    )
