"""Intent agent — classifies request and routing needs."""

from __future__ import annotations

from uuid import UUID

from app.intent.engine import IntentEngine
from app.runtime.state import AgentRuntimeState
from app.schemas.chat import ChatMessage, ChatRequest, ChatRole


class IntentRuntimeAgent:
    name = "intent"

    def __init__(self) -> None:
        self._engine = IntentEngine()

    async def run(self, state: AgentRuntimeState) -> dict:
        req = ChatRequest(
            tenant_id=UUID(state["tenant_id"]),
            session_id=state.get("session_id", "runtime"),
            messages=[
                ChatMessage(role=ChatRole.user, content=state.get("task", "")),
            ],
            use_rag=False,
            metadata={"skip_intent_layer": False},
        )
        plan = self._engine.evaluate(req, state.get("task", ""))
        return {
            "intent": plan.intent.value,
            "risk": plan.security_risk.value,
            "requires_rag": plan.requires_rag,
            "requires_tools": plan.requires_tools,
            "requires_workflow": plan.requires_workflow,
            "requires_approval": plan.requires_approval,
            "confidence": plan.confidence,
            "workflow_id_detected": plan.workflow_id,
            "suggested_tools": plan.suggested_tools,
            "blocked": plan.blocked,
            "block_reason": plan.block_reason,
        }
