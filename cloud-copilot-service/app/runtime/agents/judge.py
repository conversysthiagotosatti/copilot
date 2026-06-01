"""Judge runtime agent — governance validation node."""

from __future__ import annotations

from app.judge import JudgeEvaluationContext, JudgeOrchestrator, RetrievedChunk
from app.runtime.state import AgentRuntimeState


class JudgeRuntimeAgent:
    name = "judge"

    def __init__(self) -> None:
        self._orchestrator = JudgeOrchestrator()

    async def run(self, state: AgentRuntimeState) -> dict:
        ctx = self._build_context(state)
        result = await self._orchestrator.evaluate(ctx)
        blocked = state.get("blocked", False) or result.decision.blocked
        return {
            "judge_result": result.to_public_dict(),
            "blocked": blocked,
            "block_reason": (
                ", ".join(result.decision.block_reasons)
                if result.decision.block_reasons
                else state.get("block_reason")
            ),
            "awaiting_approval": state.get("awaiting_approval", False)
            or result.decision.escalated,
            "status": "judge_blocked" if blocked else state.get("status", "judge_ok"),
        }

    def _build_context(self, state: AgentRuntimeState) -> JudgeEvaluationContext:
        rag = state.get("rag_result") or {}
        chunks_raw = rag.get("context") or []
        chunks: list[RetrievedChunk] = []
        for i, c in enumerate(chunks_raw):
            if isinstance(c, dict):
                chunks.append(
                    RetrievedChunk(
                        id=str(c.get("id", i)),
                        text=str(c.get("text", c.get("content", "")))[:4000],
                        score=float(c.get("score", 0.0)),
                        metadata=c.get("metadata") or {},
                    )
                )

        planner = state.get("planner_result") or {}
        steps = planner.get("steps") or state.get("execution_plan") or []

        return JudgeEvaluationContext(
            tenant_id=str(state["tenant_id"]),
            trace_id=str(state.get("trace_id") or ""),
            user_id=state.get("user_id"),
            workflow_id=state.get("workflow_id"),
            session_id=state.get("session_id"),
            user_prompt=str(state.get("task") or ""),
            llm_response=str(state.get("response") or ""),
            retrieved_chunks=chunks,
            requires_rag=bool(state.get("requires_rag")),
            requires_tools=bool(state.get("requires_tools")),
            planned_tools=[
                s.get("agent") for s in steps if isinstance(s, dict) and s.get("agent")
            ],
            tool_results=list(state.get("tool_results") or []),
            retry_count=int(state.get("retry_count", 0)),
            workflow_steps=steps if isinstance(steps, list) else [],
            security_flags=list(state.get("security_flags") or []),
            risk_level=str(state.get("risk_level", "low")),
            metadata={"workflow": state.get("telemetry") or {}},
        )
