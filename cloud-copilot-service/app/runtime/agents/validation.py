"""Validation agent — output and policy compliance."""

from __future__ import annotations

from app.runtime.state import AgentRuntimeState


class ValidationRuntimeAgent:
    name = "validation"

    async def run(self, state: AgentRuntimeState) -> dict:
        tool_results = state.get("tool_results") or []
        issues: list[str] = []

        if state.get("blocked"):
            issues.append("workflow_blocked")

        for tr in tool_results:
            if isinstance(tr, dict) and tr.get("status") not in (None, "ok", "skipped"):
                issues.append(f"tool_failed:{tr.get('tool')}")

        rag = state.get("rag_result") or {}
        if state.get("requires_rag") and not rag.get("context") and not rag.get("error"):
            issues.append("rag_empty_context")

        compliant = len(issues) == 0
        return {
            "compliant": compliant,
            "issues": issues,
            "policy_version": "1.0",
        }
