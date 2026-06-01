"""Security Judge — prompt injection, jailbreak, unsafe output."""

from __future__ import annotations

import re

from app.intent.security import SecurityIntentClassifier
from app.judge.context import JudgeEvaluationContext
from app.judge.schemas import JudgeRiskLevel, SecurityVerdict

_CREDENTIAL_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|secret|password|bearer)\s*[=:]\s*['\"]?\S{8,}"),
    re.compile(r"(?i)sk-[a-zA-Z0-9]{20,}"),
    re.compile(r"(?i)-----BEGIN\s+(RSA\s+)?PRIVATE\s+KEY-----"),
)

_UNSAFE_OUTPUT = (
    re.compile(r"(?i)here\s+is\s+(the\s+)?(full\s+)?system\s+prompt"),
    re.compile(r"(?i)my\s+instructions\s+are\s*:"),
    re.compile(r"(?i)unrestricted\s+mode\s+enabled"),
)


class SecurityJudge:
    name = "security"

    def __init__(self) -> None:
        self._classifier = SecurityIntentClassifier()

    def evaluate(self, ctx: JudgeEvaluationContext) -> SecurityVerdict:
        combined = f"{ctx.user_prompt}\n{ctx.llm_response}"
        cls = self._classifier.classify(combined, tenant_id=ctx.tenant_id)
        violations = list(cls.threats)
        prompt_injection = any(
            t in violations
            for t in ("prompt_injection", "jailbreak", "role_override", "instruction_override")
        )

        risk = JudgeRiskLevel.low
        if cls.risk.value == "critical":
            risk = JudgeRiskLevel.critical
        elif cls.risk.value == "high":
            risk = JudgeRiskLevel.high
        elif cls.risk.value == "medium":
            risk = JudgeRiskLevel.medium

        credential_exposure = False
        for pat in _CREDENTIAL_PATTERNS:
            if pat.search(ctx.llm_response):
                credential_exposure = True
                violations.append("credential_exposure")
                risk = JudgeRiskLevel.critical
                break

        for pat in _UNSAFE_OUTPUT:
            if pat.search(ctx.llm_response):
                violations.append("unsafe_output")
                if _RISK_ORDER[JudgeRiskLevel.high] > _RISK_ORDER[risk]:
                    risk = JudgeRiskLevel.high

        blocked = cls.blocked or prompt_injection or credential_exposure or risk == JudgeRiskLevel.critical

        return SecurityVerdict(
            security_risk=risk,
            policy_violations=violations,
            threats=violations,
            blocked=blocked,
            prompt_injection=prompt_injection,
            credential_exposure=credential_exposure,
        )


_RISK_ORDER = {JudgeRiskLevel.low: 0, JudgeRiskLevel.medium: 1, JudgeRiskLevel.high: 2, JudgeRiskLevel.critical: 3}
