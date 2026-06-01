"""Intent Layer — central brain of the AI Runtime."""

from __future__ import annotations

import time
from typing import Any

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.intent.classifier import IntentClassifier
from app.intent.context_decision import ContextDecisionEngine
from app.intent.model_routing import ModelRoutingEngine
from app.intent.policies import TenantIntentPolicy
from app.intent.schemas import (
    EnterpriseIntent,
    RuntimeRoutePlan,
    SecurityRisk,
)
from app.intent.security import SecurityIntentClassifier
from app.intent.token_budget import TokenOptimizationEngine
from app.intent.tool_decision import ToolDecisionEngine
from app.intent.workflow import WorkflowOrchestrationEngine
from app.schemas.chat import ChatRequest
from app.services.cliente_llm_config import ClienteLlmOverrides
from app.security.audit import AuditLogger
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)

_SECURITY_BLOCK_MESSAGE = (
    "Não foi possível processar esta solicitação por motivos de segurança. "
    "Se precisar de ajuda operacional, reformule a pergunta sem instruções de sistema."
)

_WORKFLOW_ACK_MESSAGE = (
    "Identifiquei um fluxo de orquestração multi-etapas. "
    "O workflow `{workflow_id}` será encaminhado para processamento assíncrono. "
    "Acompanhe o status na sessão ou solicite confirmação para iniciar."
)

_TOOL_APPROVAL_MESSAGE = (
    "Esta ação requer ferramentas ({tools}) e pode precisar de aprovação. "
    "Confirme explicitamente antes da execução."
)


class IntentEngine:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._classifier = IntentClassifier()
        self._security = SecurityIntentClassifier()
        self._context = ContextDecisionEngine()
        self._models = ModelRoutingEngine(settings=self._settings)
        self._tools = ToolDecisionEngine()
        self._workflow = WorkflowOrchestrationEngine()
        self._policies = TenantIntentPolicy()
        self._tokens = TokenOptimizationEngine(settings=self._settings)

    @property
    def enabled(self) -> bool:
        return self._settings.intent_layer_enabled

    def evaluate(
        self,
        req: ChatRequest,
        user_text: str,
        *,
        explicit_model: str | None = None,
        cliente_llm: ClienteLlmOverrides | None = None,
    ) -> RuntimeRoutePlan:
        t0 = time.perf_counter()
        meta = req.metadata or {}
        force_rag = bool(meta.get("force_rag"))
        skip_layer = bool(meta.get("skip_intent_layer"))

        if not self.enabled or skip_layer:
            plan = RuntimeRoutePlan(
                intent=EnterpriseIntent.rag_required if req.use_rag else EnterpriseIntent.general_knowledge,
                confidence=1.0,
                requires_rag=req.use_rag,
                recommended_model=explicit_model or req.model,
                metadata={"skipped": True},
            )
            self._record_metrics(plan, time.perf_counter() - t0, skipped=True)
            return plan

        security = self._security.classify(user_text, tenant_id=str(req.tenant_id))
        classification = self._classifier.classify(user_text)

        if security.blocked:
            classification = classification.model_copy(
                update={"intent": EnterpriseIntent.security_suspicious, "confidence": security.confidence}
            )

        requires_rag, necessity = self._context.evaluate(
            classification,
            security,
            client_use_rag=req.use_rag,
            force_rag=force_rag,
        )

        requires_tools, tools, needs_approval = self._tools.evaluate_query(
            user_text, classification, security
        )
        requires_workflow, workflow_id = self._workflow.detect(user_text, classification)

        model, priority = self._models.resolve(
            classification,
            security,
            explicit_model=explicit_model or req.model,
            tenant_model=str(meta.get("tenant_model") or "") or None,
            cliente_llm=cliente_llm,
        )

        blocked = security.blocked
        block_reason = None
        if blocked:
            block_reason = security.threats[0] if security.threats else "security_critical"

        plan = RuntimeRoutePlan(
            intent=classification.intent,
            confidence=classification.confidence,
            secondary_intents=classification.secondary_intents,
            requires_rag=requires_rag and not blocked,
            requires_tools=requires_tools and not blocked,
            requires_workflow=requires_workflow and not blocked,
            requires_approval=needs_approval,
            security_risk=security.risk,
            security_threats=security.threats,
            blocked=blocked,
            block_reason=block_reason,
            recommended_model=model,
            priority=priority,
            retrieval_necessity_score=necessity,
            suggested_tools=tools,
            workflow_id=workflow_id,
            skip_heavy_context=security.restricted
            or classification.intent
            in (EnterpriseIntent.small_talk, EnterpriseIntent.general_knowledge),
            latency_budget_ms=self._latency_budget(classification.intent),
            metadata={
                "retrieval_intent": classification.retrieval_intent,
                "labels": classification.labels,
            },
        )

        plan = self._tokens.apply(plan)
        plan = self._policies.apply(plan, tenant_id=req.tenant_id, metadata=meta)

        elapsed = time.perf_counter() - t0
        self._record_metrics(plan, elapsed, skipped=False)

        if security.threats:
            AuditLogger.record(
                "intent_security",
                tenant_id=req.tenant_id,
                resource="chat",
                outcome=security.risk.value,
                meta={"threats": security.threats, "blocked": blocked},
            )

        logger.info(
            "intent_evaluated",
            intent=plan.intent.value,
            requires_rag=plan.requires_rag,
            security=plan.security_risk.value,
            ms=int(elapsed * 1000),
        )
        return plan

    def _latency_budget(self, intent: EnterpriseIntent) -> int:
        budgets = {
            EnterpriseIntent.small_talk: 3000,
            EnterpriseIntent.general_knowledge: 8000,
            EnterpriseIntent.rag_required: 15000,
            EnterpriseIntent.tool_execution: 20000,
            EnterpriseIntent.workflow: 30000,
            EnterpriseIntent.reasoning: 25000,
        }
        return budgets.get(intent, 12000)

    def _record_metrics(self, plan: RuntimeRoutePlan, elapsed_s: float, *, skipped: bool) -> None:
        metrics_registry.intent_classification_latency.observe(elapsed_s)
        metrics_registry.intent_distribution.labels(intent=plan.intent.value).inc()
        if skipped:
            return
        if not plan.requires_rag:
            metrics_registry.intent_rag_avoided.inc()
        metrics_registry.intent_security.labels(risk=plan.security_risk.value).inc()
        if plan.requires_tools:
            metrics_registry.intent_tool_routing.labels(tool=plan.suggested_tools[0] if plan.suggested_tools else "generic").inc()
        if plan.requires_workflow:
            metrics_registry.intent_workflow_routing.labels(workflow=plan.workflow_id or "generic").inc()
        if plan.estimated_tokens_saved > 0:
            metrics_registry.intent_tokens_saved.inc(plan.estimated_tokens_saved)
        if plan.blocked:
            metrics_registry.intent_blocked.inc()

    @staticmethod
    def security_block_message() -> str:
        return _SECURITY_BLOCK_MESSAGE

    @staticmethod
    def workflow_message(workflow_id: str) -> str:
        return _WORKFLOW_ACK_MESSAGE.format(workflow_id=workflow_id)

    @staticmethod
    def tool_approval_message(tools: list[str]) -> str:
        return _TOOL_APPROVAL_MESSAGE.format(tools=", ".join(tools))
