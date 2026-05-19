"""Semantic intent classifier (heuristic + retrieval-intent bridge, no LLM latency)."""

from __future__ import annotations

import re

from app.intent.normalize import normalize_query
from app.intent.schemas import EnterpriseIntent, IntentClassification
from app.rag.intent_detection import detect_intent as detect_retrieval_intent

_SMALL_TALK = re.compile(
    r"^(oi|olá|ola|hello|hi|hey|bom dia|boa tarde|boa noite|obrigad|thanks|tchau|bye"
    r"|como vai|tudo bem|ok|okay|valeu)[\s\?\!\.]*$",
    re.I,
)
_GENERAL_KNOWLEDGE = re.compile(
    r"\b(o que é|what is|explain|explique|defina|define|conceito de|como funciona)\b"
    r".*\b(kubernetes|oauth|oauth2|vmware|terraform|docker|api rest|ssl|tls|vpn)\b",
    re.I,
)
_GENERAL_KNOWLEDGE_SHORT = re.compile(r"^(what is|explain|o que é)\s+\w+", re.I)
_INTERNAL_RAG = re.compile(
    r"\b(runbook|procedimento interno|nossa empresa|conversys|tenant|"
    r"documentação interna|política da empresa|workflow de|como fazemos aqui|"
    r"manual operacional|base de conhecimento|kb intern)\b",
    re.I,
)
_TOOL_ACTION = re.compile(
    r"\b(criar|create|provisionar|provision|deploy|executar|execute|aplicar|apply|"
    r"reiniciar|restart|destruir|destroy|scale|escalar)\b"
    r".*\b(vm|máquina|cluster|terraform|serviço|service|pod|namespace)\b"
    r"|\b(terraform apply|kubectl apply|helm install)\b",
    re.I,
)
_WORKFLOW = re.compile(
    r"\b(onboarding|provisionar ambiente|deploy stack|pipeline completo|"
    r"orquestrar|multi-?step|workflow de provisionamento|application stack)\b",
    re.I,
)
_REASONING = re.compile(
    r"\b(compare|analise|analyze|trade-?off|arquitetura|design|estratégia|"
    r"pros and cons|vantagens e desvantagens|otimizar custo)\b",
    re.I,
)
_TENANT_SPECIFIC = re.compile(
    r"\b(nosso|nossa|interno|cliente|ambiente prod|homolog|runbook)\b",
    re.I,
)


class IntentClassifier:
    def classify(self, query: str) -> IntentClassification:
        q = normalize_query(query)
        if not q:
            return IntentClassification(
                intent=EnterpriseIntent.small_talk,
                confidence=0.99,
                retrieval_intent="simple",
                complexity=0.0,
            )

        retrieval = detect_retrieval_intent(query)
        labels: list[str] = []
        scores: dict[EnterpriseIntent, float] = {}

        if _SMALL_TALK.match(q) or len(q.split()) <= 2:
            scores[EnterpriseIntent.small_talk] = 0.92

        if (
            _GENERAL_KNOWLEDGE.search(q) or _GENERAL_KNOWLEDGE_SHORT.search(q)
        ) and not _INTERNAL_RAG.search(q):
            scores[EnterpriseIntent.general_knowledge] = 0.88
            labels.append("general_knowledge_pattern")

        if _INTERNAL_RAG.search(q) or _TENANT_SPECIFIC.search(q):
            scores[EnterpriseIntent.rag_required] = max(scores.get(EnterpriseIntent.rag_required, 0), 0.85)
            labels.append("internal_context")

        if retrieval.intent.value in ("procedural", "troubleshoot", "config"):
            scores[EnterpriseIntent.rag_required] = max(
                scores.get(EnterpriseIntent.rag_required, 0),
                0.75 + retrieval.complexity * 0.15,
            )
            labels.append(f"retrieval_{retrieval.intent.value}")

        if _TOOL_ACTION.search(q):
            scores[EnterpriseIntent.tool_execution] = 0.9
            labels.append("action_verb")

        if _WORKFLOW.search(q):
            scores[EnterpriseIntent.workflow] = 0.87
            labels.append("workflow_pattern")

        if _REASONING.search(q) or retrieval.complexity >= 0.65:
            scores[EnterpriseIntent.reasoning] = max(
                scores.get(EnterpriseIntent.reasoning, 0),
                0.7 + retrieval.complexity * 0.2,
            )

        if not scores:
            if "?" in q and len(q.split()) <= 12:
                scores[EnterpriseIntent.general_knowledge] = 0.55
            else:
                scores[EnterpriseIntent.rag_required] = 0.5

        primary = max(scores, key=scores.get)  # type: ignore[arg-type]
        primary_conf = scores[primary]
        secondary = sorted(
            (i for i in scores if i != primary),
            key=lambda i: scores[i],
            reverse=True,
        )[:2]

        return IntentClassification(
            intent=primary,
            confidence=min(0.99, primary_conf),
            secondary_intents=secondary,
            labels=labels,
            retrieval_intent=retrieval.intent.value,
            complexity=retrieval.complexity,
        )
