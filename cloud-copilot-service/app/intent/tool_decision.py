"""Tool decision engine — which tools, approval, safety."""

from __future__ import annotations

import re

from app.intent.schemas import EnterpriseIntent, IntentClassification, SecurityClassification, SecurityRisk

_TOOL_MAP: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(terraform|\.tf)\b"), "terraform"),
    (re.compile(r"(?i)\b(kubernetes|k8s|kubectl|helm)\b"), "kubernetes"),
    (re.compile(r"(?i)\b(vm|virtual machine|máquina virtual)\b"), "provisioning"),
    (re.compile(r"(?i)\b(ligar|desligar|reiniciar|restart|reboot|power\s*(on|off))\b.*\b(vm|m[aá]quina|inst[aâ]ncia|servidor)\b"), "machine_control"),
    (re.compile(r"(?i)\b(ssh|acessar)\b.*\b(vm|m[aá]quina|inst[aâ]ncia|servidor)\b"), "machine_control"),
    (re.compile(r"(?i)\b(restart|reiniciar)\s+(serviço|service)\b"), "operations"),
    (re.compile(r"(?i)\b(custo|finops|billing)\b"), "finops"),
    (re.compile(r"(?i)\b(segurança|security scan)\b"), "security"),
)

_DESTRUCTIVE = re.compile(
    r"(?i)\b(delete|destroy|remove|drop|purge|wipe|format)\b",
)


class ToolDecisionEngine:
    def evaluate(
        self,
        classification: IntentClassification,
        security: SecurityClassification,
    ) -> tuple[bool, list[str], bool]:
        if security.risk in (SecurityRisk.critical, SecurityRisk.high):
            return False, [], False

        if classification.intent not in (
            EnterpriseIntent.tool_execution,
            EnterpriseIntent.workflow,
        ):
            if EnterpriseIntent.tool_execution not in classification.secondary_intents:
                return False, [], False

        q = classification.labels  # not full query — re-match via labels insufficient
        tools: list[str] = []
        requires = classification.intent == EnterpriseIntent.tool_execution

        return requires, tools, False

    def evaluate_query(
        self,
        query: str,
        classification: IntentClassification,
        security: SecurityClassification,
    ) -> tuple[bool, list[str], bool]:
        if security.risk in (SecurityRisk.critical, SecurityRisk.high):
            return False, [], False

        if classification.intent not in (
            EnterpriseIntent.tool_execution,
            EnterpriseIntent.workflow,
        ) and EnterpriseIntent.tool_execution not in classification.secondary_intents:
            return False, [], False

        tools: list[str] = []
        for pat, name in _TOOL_MAP:
            if pat.search(query):
                tools.append(name)
        if not tools and classification.intent == EnterpriseIntent.tool_execution:
            tools.append("generic_action")

        approval = bool(_DESTRUCTIVE.search(query)) or security.risk == SecurityRisk.medium
        return True, tools, approval
