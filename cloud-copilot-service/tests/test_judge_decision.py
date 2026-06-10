"""Unit tests for Judge Decision Engine."""

from app.judge.decision import DecisionEngine
from app.judge.schemas import (
    FinOpsVerdict,
    GroundednessVerdict,
    JudgeAggregateResult,
    JudgeRiskLevel,
    SecurityVerdict,
    TenantVerdict,
    ToolVerdict,
    WorkflowVerdict,
    QualityVerdict,
)
from app.judge.thresholds import JudgeThresholds


def _base_result(**kwargs) -> JudgeAggregateResult:
    return JudgeAggregateResult(
        tenant_id="00000000-0000-0000-0000-000000000001",
        trace_id="trace-1",
        metadata={"requires_rag": True},
        **kwargs,
    )


def test_decision_approves_healthy_response():
    result = _base_result(
        groundedness=GroundednessVerdict(
            groundedness_score=0.92,
            hallucination_risk=0.05,
            approved=True,
        ),
        security=SecurityVerdict(security_risk=JudgeRiskLevel.low),
        tenant=TenantVerdict(tenant_safe=True),
        tool=ToolVerdict(tool_safe=True),
        workflow=WorkflowVerdict(efficiency_score=0.9),
        quality=QualityVerdict(quality_score=0.9),
        finops=FinOpsVerdict(token_efficiency=0.85),
    )
    decision = DecisionEngine().decide(result, JudgeThresholds())
    assert decision.approved
    assert not decision.blocked
    assert decision.final_score >= 0.7


def test_decision_blocks_high_hallucination():
    result = _base_result(
        groundedness=GroundednessVerdict(
            groundedness_score=0.4,
            hallucination_risk=0.85,
            approved=False,
        ),
    )
    result.metadata["regeneration_attempt"] = 1
    decision = DecisionEngine().decide(result, JudgeThresholds(hallucination_maximum=0.2))
    assert decision.blocked
    assert any("hallucination" in r for r in decision.block_reasons)


def test_decision_blocks_tenant_violation():
    result = _base_result(tenant=TenantVerdict(tenant_safe=False, tenant_violation=True))
    decision = DecisionEngine().decide(result, JudgeThresholds())
    assert decision.blocked
    assert "tenant_violation" in decision.block_reasons
