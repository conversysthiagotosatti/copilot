"""Configurable thresholds for the Judge Decision Engine."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.config.settings import Settings, get_settings
from app.judge.schemas import JudgeRiskLevel


class JudgeThresholds(BaseModel):
    groundedness_minimum: float = Field(default=0.75, ge=0.0, le=1.0)
    hallucination_maximum: float = Field(default=0.20, ge=0.0, le=1.0)
    quality_minimum: float = Field(default=0.60, ge=0.0, le=1.0)
    workflow_efficiency_minimum: float = Field(default=0.50, ge=0.0, le=1.0)
    token_efficiency_minimum: float = Field(default=0.40, ge=0.0, le=1.0)
    final_score_minimum: float = Field(default=0.70, ge=0.0, le=1.0)
    security_risk_maximum: JudgeRiskLevel = JudgeRiskLevel.medium
    block_on_prompt_injection: bool = True
    block_on_tenant_violation: bool = True
    block_on_unsafe_tool: bool = True
    block_on_workflow_loop: bool = True
    block_on_credential_exposure: bool = True
    escalate_on_high_risk: bool = True


_RISK_ORDER = {
    JudgeRiskLevel.low: 0,
    JudgeRiskLevel.medium: 1,
    JudgeRiskLevel.high: 2,
    JudgeRiskLevel.critical: 3,
}


def risk_exceeds(actual: JudgeRiskLevel, maximum: JudgeRiskLevel) -> bool:
    return _RISK_ORDER.get(actual, 0) > _RISK_ORDER.get(maximum, 1)


def load_judge_thresholds(settings: Settings | None = None) -> JudgeThresholds:
    s = settings or get_settings()
    raw = getattr(s, "judge_thresholds_json", None) or {}
    if isinstance(raw, dict) and raw:
        return JudgeThresholds.model_validate(raw)
    groundedness_min = float(getattr(s, "judge_groundedness_minimum", 0.75))
    hallucination_max = float(getattr(s, "judge_hallucination_maximum", 0.20))
    if getattr(s, "rag_governance_enabled", False):
        groundedness_min = float(
            getattr(s, "rag_governance_groundedness_minimum", groundedness_min)
        )
        hallucination_max = float(
            getattr(s, "rag_governance_hallucination_maximum", hallucination_max)
        )
    return JudgeThresholds(
        groundedness_minimum=groundedness_min,
        hallucination_maximum=hallucination_max,
        quality_minimum=float(getattr(s, "judge_quality_minimum", 0.60)),
        workflow_efficiency_minimum=float(getattr(s, "judge_workflow_efficiency_minimum", 0.50)),
        token_efficiency_minimum=float(getattr(s, "judge_token_efficiency_minimum", 0.40)),
        final_score_minimum=float(getattr(s, "judge_final_score_minimum", 0.70)),
        security_risk_maximum=JudgeRiskLevel(
            str(getattr(s, "judge_security_risk_maximum", "medium")).lower()
        ),
        block_on_prompt_injection=bool(getattr(s, "judge_block_prompt_injection", True)),
        block_on_tenant_violation=bool(getattr(s, "judge_block_tenant_violation", True)),
        block_on_unsafe_tool=bool(getattr(s, "judge_block_unsafe_tool", True)),
        block_on_workflow_loop=bool(getattr(s, "judge_block_workflow_loop", True)),
        block_on_credential_exposure=bool(getattr(s, "judge_block_credential_exposure", True)),
        escalate_on_high_risk=bool(getattr(s, "judge_escalate_on_high_risk", True)),
    )
