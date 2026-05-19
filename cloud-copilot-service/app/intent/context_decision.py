"""Context need evaluation — does this query REALLY require RAG?"""

from __future__ import annotations

from app.intent.schemas import EnterpriseIntent, IntentClassification, SecurityClassification, SecurityRisk


class ContextDecisionEngine:
    def evaluate(
        self,
        classification: IntentClassification,
        security: SecurityClassification,
        *,
        client_use_rag: bool,
        force_rag: bool = False,
    ) -> tuple[bool, float]:
        if force_rag:
            return True, 1.0

        if security.risk in (SecurityRisk.critical, SecurityRisk.high):
            return False, 0.0

        if security.restricted:
            return False, 0.05

        intent = classification.intent
        necessity = 0.0

        if intent == EnterpriseIntent.rag_required:
            necessity = 0.92
        elif intent == EnterpriseIntent.tool_execution:
            necessity = 0.55
        elif intent == EnterpriseIntent.workflow:
            necessity = 0.7
        elif intent == EnterpriseIntent.reasoning:
            necessity = 0.45
        elif intent == EnterpriseIntent.general_knowledge:
            necessity = 0.08
        elif intent == EnterpriseIntent.small_talk:
            necessity = 0.02
        elif intent == EnterpriseIntent.security_suspicious:
            necessity = 0.0
        else:
            necessity = 0.35

        if classification.retrieval_intent in ("procedural", "troubleshoot", "config"):
            necessity = max(necessity, 0.75)

        if EnterpriseIntent.rag_required in classification.secondary_intents:
            necessity = max(necessity, 0.65)

        requires = necessity >= 0.4 and client_use_rag

        if intent in (EnterpriseIntent.general_knowledge, EnterpriseIntent.small_talk):
            requires = False

        return requires, necessity
