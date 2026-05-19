"""Tenant-aware policy overlay on intent decisions."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.intent.schemas import RuntimeRoutePlan, SecurityRisk


class TenantIntentPolicy:
    def apply(
        self,
        plan: RuntimeRoutePlan,
        *,
        tenant_id: UUID,
        metadata: dict[str, Any],
    ) -> RuntimeRoutePlan:
        policy = metadata.get("tenant_policy") or metadata.get("intent_policy") or {}
        if isinstance(policy, str):
            policy = {"raw": policy}

        modules = metadata.get("allowed_modules") or policy.get("allowed_modules")
        if modules and plan.suggested_tools:
            allowed = {str(m).lower() for m in modules}
            plan.suggested_tools = [t for t in plan.suggested_tools if t in allowed]

        if metadata.get("rag_required") is True:
            plan.requires_rag = True
            plan.retrieval_necessity_score = max(plan.retrieval_necessity_score, 0.95)

        if metadata.get("rag_disabled") is True:
            plan.requires_rag = False
            plan.retrieval_necessity_score = 0.0

        if metadata.get("force_tools") is True:
            plan.requires_tools = True

        if policy.get("block_tools"):
            plan.requires_tools = False
            plan.suggested_tools = []

        max_risk = str(policy.get("max_security_risk") or "critical").lower()
        risk_order = ("low", "medium", "high", "critical")
        if plan.security_risk.value in risk_order:
            if risk_order.index(plan.security_risk.value) > risk_order.index(
                max_risk if max_risk in risk_order else "critical"
            ):
                plan.blocked = True
                plan.block_reason = "tenant_policy_security"

        plan.metadata["tenant_id"] = str(tenant_id)
        return plan
