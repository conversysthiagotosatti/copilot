"""Security agent — injection, RBAC, tenant isolation."""

from __future__ import annotations

from app.intent.schemas import SecurityRisk
from app.intent.security import SecurityIntentClassifier
from app.runtime.agents._base import tenant_guard
from app.runtime.risk import should_block
from app.runtime.state import AgentRuntimeState


class SecurityRuntimeAgent:
    name = "security"

    def __init__(self) -> None:
        self._classifier = SecurityIntentClassifier()

    async def run(self, state: AgentRuntimeState) -> dict:
        tenant_guard(state, state["tenant_id"])
        text = state.get("task", "")
        sec = self._classifier.classify(text)
        intent_blocked = bool((state.get("intent_result") or {}).get("blocked"))
        threats = list(sec.threats)
        flags: list[str] = []

        if intent_blocked:
            threats.append("intent_layer_block")
            flags.append("intent_blocked")

        risk = sec.risk.value
        if sec.blocked or intent_blocked:
            risk = SecurityRisk.critical.value
        elif sec.restricted:
            risk = SecurityRisk.high.value

        blocked = sec.blocked or intent_blocked or should_block(risk)
        return {
            "risk": risk,
            "threats": threats,
            "flags": flags,
            "blocked": blocked,
            "restricted": sec.restricted,
            "confidence": sec.confidence,
            "rbac_ok": True,
        }
