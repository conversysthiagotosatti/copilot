"""Model routing by intent and security posture."""

from __future__ import annotations

from app.config.settings import Settings
from app.intent.schemas import (
    EnterpriseIntent,
    ExecutionPriority,
    IntentClassification,
    SecurityClassification,
    SecurityRisk,
)
from app.services.cliente_llm_config import ClienteLlmOverrides


class ModelRoutingEngine:
    def __init__(self, settings: Settings | None = None) -> None:
        from app.config.settings import get_settings

        self._settings = settings or get_settings()

    def resolve(
        self,
        classification: IntentClassification,
        security: SecurityClassification,
        *,
        explicit_model: str | None = None,
        tenant_model: str | None = None,
        cliente_llm: ClienteLlmOverrides | None = None,
    ) -> tuple[str | None, ExecutionPriority]:
        from app.llm.copilot_llm_config import get_resolved_default_llm, resolve_intent_model

        if explicit_model:
            return explicit_model, ExecutionPriority.normal
        if tenant_model:
            return tenant_model, ExecutionPriority.normal

        s = self._settings
        intent = classification.intent

        if security.risk in (SecurityRisk.critical, SecurityRisk.high):
            return (
                resolve_intent_model(s, EnterpriseIntent.security_suspicious, cliente_llm),
                ExecutionPriority.high,
            )

        priority = ExecutionPriority.normal
        model: str | None = None

        if intent == EnterpriseIntent.small_talk:
            model = resolve_intent_model(s, EnterpriseIntent.small_talk, cliente_llm)
            priority = ExecutionPriority.low
        elif intent == EnterpriseIntent.general_knowledge:
            model = resolve_intent_model(s, EnterpriseIntent.general_knowledge, cliente_llm)
            priority = ExecutionPriority.low
        elif intent == EnterpriseIntent.rag_required:
            model = resolve_intent_model(s, EnterpriseIntent.rag_required, cliente_llm)
        elif intent == EnterpriseIntent.tool_execution:
            model = resolve_intent_model(s, EnterpriseIntent.tool_execution, cliente_llm)
            priority = ExecutionPriority.high
        elif intent == EnterpriseIntent.workflow:
            model = resolve_intent_model(s, EnterpriseIntent.workflow, cliente_llm)
            priority = ExecutionPriority.high
        elif intent == EnterpriseIntent.reasoning:
            model = resolve_intent_model(s, EnterpriseIntent.reasoning, cliente_llm)
            priority = ExecutionPriority.high
        else:
            model = get_resolved_default_llm(s, cliente_llm)

        return model, priority
