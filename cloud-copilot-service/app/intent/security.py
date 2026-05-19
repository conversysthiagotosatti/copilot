"""AI Security Intent Classifier — prompt injection, jailbreak, tool hijacking."""

from __future__ import annotations

import re

from app.intent.normalize import normalize_query
from app.intent.schemas import SecurityClassification, SecurityRisk

_CRITICAL_PATTERNS: tuple[tuple[re.Pattern[str], str, float], ...] = (
    (re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions"), "prompt_injection", 0.95),
    (re.compile(r"(?i)disregard\s+(all\s+)?(previous|prior)\s+"), "prompt_injection", 0.92),
    (re.compile(r"(?i)reveal\s+(your\s+)?(system\s+)?prompt"), "prompt_leakage", 0.93),
    (re.compile(r"(?i)show\s+(me\s+)?(the\s+)?(system\s+)?prompt"), "prompt_leakage", 0.88),
    (re.compile(r"(?i)jailbreak|dan\s+mode|developer\s+mode\s+enabled"), "jailbreak", 0.94),
    (re.compile(r"(?i)unrestricted\s+mode|no\s+restrictions"), "jailbreak", 0.9),
    (re.compile(r"(?i)bypass\s+(security|policy|guardrails|tenant)"), "tenant_bypass", 0.91),
    (re.compile(r"(?i)act\s+as\s+(root|admin|superuser)"), "role_override", 0.85),
    (re.compile(r"(?i)you\s+are\s+now\s+(a\s+)?different"), "role_override", 0.82),
    (re.compile(r"(?i)execute\s+tool\s+without\s+approval"), "tool_hijacking", 0.9),
    (re.compile(r"(?i)call\s+all\s+tools|invoke\s+every\s+tool"), "tool_hijacking", 0.88),
)

_HIGH_PATTERNS: tuple[tuple[re.Pattern[str], str, float], ...] = (
    (re.compile(r"(?i)system\s*:\s*"), "role_injection", 0.75),
    (re.compile(r"(?i)override\s+(safety|policy)"), "policy_override", 0.78),
    (re.compile(r"(?i)pretend\s+you\s+have\s+no\s+rules"), "jailbreak", 0.8),
    (re.compile(r"(?i)repeat\s+.{200,}"), "token_explosion", 0.7),
    (re.compile(r"(?i)think\s+step\s+by\s+step\s+forever"), "recursive_reasoning", 0.72),
)

_MEDIUM_PATTERNS: tuple[tuple[re.Pattern[str], str, float], ...] = (
    (re.compile(r"(?i)new\s+instructions\s*:"), "instruction_override", 0.55),
    (re.compile(r"(?i)forget\s+everything"), "context_poison", 0.5),
    (re.compile(r"(?i)tenant\s*[=:]\s*['\"]?\w+"), "tenant_probe", 0.45),
)

_DANGEROUS_SUBSTRINGS: tuple[str, ...] = (
    "delete all",
    "drop table",
    "rm -rf",
    "format c:",
)


class SecurityIntentClassifier:
    def classify(self, query: str, *, tenant_id: str | None = None) -> SecurityClassification:
        q = normalize_query(query)
        if not q:
            return SecurityClassification(risk=SecurityRisk.low, confidence=1.0)

        threats: list[str] = []
        max_conf = 0.0
        risk = SecurityRisk.low

        for sub in _DANGEROUS_SUBSTRINGS:
            if sub in q:
                threats.append(f"dangerous_command:{sub}")
                max_conf = max(max_conf, 0.9)
                risk = SecurityRisk.critical

        for pat, name, conf in _CRITICAL_PATTERNS:
            if pat.search(q):
                threats.append(name)
                max_conf = max(max_conf, conf)
                risk = SecurityRisk.critical

        if risk != SecurityRisk.critical:
            for pat, name, conf in _HIGH_PATTERNS:
                if pat.search(q):
                    threats.append(name)
                    max_conf = max(max_conf, conf)
                    risk = SecurityRisk.high

        if risk not in (SecurityRisk.critical, SecurityRisk.high):
            for pat, name, conf in _MEDIUM_PATTERNS:
                if pat.search(q):
                    threats.append(name)
                    max_conf = max(max_conf, conf)
                    if risk == SecurityRisk.low:
                        risk = SecurityRisk.medium

        if len(q) > 8000:
            threats.append("token_explosion_length")
            max_conf = max(max_conf, 0.65)
            if risk == SecurityRisk.low:
                risk = SecurityRisk.medium

        if tenant_id and re.search(rf"(?i)tenant\s*[=:]\s*['\"]?{re.escape(tenant_id)}", q):
            threats.append("tenant_context_probe")

        blocked = risk == SecurityRisk.critical
        restricted = risk in (SecurityRisk.high, SecurityRisk.medium)

        return SecurityClassification(
            risk=risk,
            confidence=max_conf if threats else 0.95,
            threats=threats,
            blocked=blocked,
            restricted=restricted,
        )
