"""Model routing by intent and security posture."""

from __future__ import annotations

from app.config.settings import Settings
from app.intent.schemas import EnterpriseIntent, ExecutionPriority, IntentClassification, SecurityRisk, SecurityClassification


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
    ) -> tuple[str | None, ExecutionPriority]:
        if explicit_model:
            return explicit_model, ExecutionPriority.normal
        if tenant_model:
            return tenant_model, ExecutionPriority.normal

        s = self._settings
        intent = classification.intent

        if security.risk in (SecurityRisk.critical, SecurityRisk.high):
            return s.intent_model_security, ExecutionPriority.high

        priority = ExecutionPriority.normal
        model: str | None = None

        if intent == EnterpriseIntent.small_talk:
            model = s.intent_model_small_talk
            priority = ExecutionPriority.low
        elif intent == EnterpriseIntent.general_knowledge:
            model = s.intent_model_general
            priority = ExecutionPriority.low
        elif intent == EnterpriseIntent.rag_required:
            model = s.intent_model_rag
        elif intent == EnterpriseIntent.tool_execution:
            model = s.intent_model_tools
            priority = ExecutionPriority.high
        elif intent == EnterpriseIntent.workflow:
            model = s.intent_model_workflow
            priority = ExecutionPriority.high
        elif intent == EnterpriseIntent.reasoning:
            model = s.intent_model_reasoning
            priority = ExecutionPriority.high
        else:
            model = s.default_llm_model

        return model, priority
