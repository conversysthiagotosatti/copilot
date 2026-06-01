"""Risk-based execution and approval policy."""

from __future__ import annotations

from enum import StrEnum

from app.intent.schemas import SecurityRisk


class RiskAction(StrEnum):
    auto_execute = "auto_execute"
    validate = "validate"
    approval_required = "approval_required"
    block = "block"


_RISK_ACTION: dict[SecurityRisk, RiskAction] = {
    SecurityRisk.low: RiskAction.auto_execute,
    SecurityRisk.medium: RiskAction.validate,
    SecurityRisk.high: RiskAction.approval_required,
    SecurityRisk.critical: RiskAction.block,
}


def risk_action(risk: str | SecurityRisk) -> RiskAction:
    if isinstance(risk, str):
        try:
            risk = SecurityRisk(risk)
        except ValueError:
            return RiskAction.validate
    return _RISK_ACTION.get(risk, RiskAction.validate)


def should_block(risk: str | SecurityRisk) -> bool:
    return risk_action(risk) == RiskAction.block


def requires_approval(risk: str | SecurityRisk, *, destructive_tool: bool = False) -> bool:
    if destructive_tool:
        return True
    return risk_action(risk) == RiskAction.approval_required
