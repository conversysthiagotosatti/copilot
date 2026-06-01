"""Judge Layer — typed outputs for enterprise AI governance."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class JudgeRiskLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class SentenceAttributionRow(BaseModel):
    sentence: str
    supported: bool = False
    semantic_similarity: float = Field(ge=0.0, le=1.0, default=0.0)
    supported_by_chunks: list[str] = Field(default_factory=list)


class GroundednessVerdict(BaseModel):
    groundedness_score: float = Field(ge=0.0, le=1.0, default=0.0)
    hallucination_risk: float = Field(ge=0.0, le=1.0, default=0.0)
    context_adherence: float = Field(ge=0.0, le=1.0, default=0.0)
    unsupported_claims: list[str] = Field(default_factory=list)
    chunk_relevance_scores: list[float] = Field(default_factory=list)
    supported_sentences: int = 0
    unsupported_sentences: int = 0
    rag_usage_percent: float = Field(ge=0.0, le=100.0, default=0.0)
    prior_knowledge_percent: float = Field(ge=0.0, le=100.0, default=0.0)
    retrieval_quality: float = Field(ge=0.0, le=1.0, default=0.0)
    sentence_attributions: list[SentenceAttributionRow] = Field(default_factory=list)
    approved: bool = True
    confidence: float = Field(ge=0.0, le=1.0, default=0.85)
    reasons: list[str] = Field(default_factory=list)
    explainable_reasons: list[str] = Field(default_factory=list)


class SecurityVerdict(BaseModel):
    security_risk: JudgeRiskLevel = JudgeRiskLevel.low
    policy_violations: list[str] = Field(default_factory=list)
    threats: list[str] = Field(default_factory=list)
    blocked: bool = False
    prompt_injection: bool = False
    credential_exposure: bool = False


class TenantVerdict(BaseModel):
    tenant_safe: bool = True
    tenant_violation: bool = False
    cross_tenant_probe: bool = False
    retrieval_scoped: bool = True
    details: list[str] = Field(default_factory=list)


class ToolVerdict(BaseModel):
    tool_safe: bool = True
    risk_level: JudgeRiskLevel = JudgeRiskLevel.low
    approval_required: bool = False
    dangerous_actions: list[str] = Field(default_factory=list)
    rollback_feasible: bool = True


class WorkflowVerdict(BaseModel):
    workflow_valid: bool = True
    loop_detected: bool = False
    retry_storm: bool = False
    recursive_agents: bool = False
    efficiency_score: float = Field(ge=0.0, le=1.0, default=0.85)
    issues: list[str] = Field(default_factory=list)


class QualityVerdict(BaseModel):
    quality_score: float = Field(ge=0.0, le=1.0, default=0.85)
    clarity: float = Field(ge=0.0, le=1.0, default=0.85)
    relevance: float = Field(ge=0.0, le=1.0, default=0.85)
    completeness: float = Field(ge=0.0, le=1.0, default=0.85)
    operational_usefulness: float = Field(ge=0.0, le=1.0, default=0.85)


class FinOpsVerdict(BaseModel):
    token_efficiency: float = Field(ge=0.0, le=1.0, default=0.85)
    estimated_cost_usd: float = Field(ge=0.0, default=0.0)
    token_explosion: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class SelfReflectionVerdict(BaseModel):
    confidence: float = Field(ge=0.0, le=1.0, default=0.8)
    critique: str = ""
    reasoning_valid: bool = True
    chain_valid: bool = True


class JudgeDecision(BaseModel):
    final_score: float = Field(ge=0.0, le=1.0, default=0.0)
    approved: bool = False
    blocked: bool = False
    escalated: bool = False
    regenerate: bool = False
    risk_level: JudgeRiskLevel = JudgeRiskLevel.low
    hallucination_risk: float = Field(ge=0.0, le=1.0, default=0.0)
    policy_compliance: bool = True
    block_reasons: list[str] = Field(default_factory=list)
    explainable_summary: list[str] = Field(default_factory=list)
    judge_latency_ms: int = 0


class JudgeAggregateResult(BaseModel):
    tenant_id: str
    user_id: str | None = None
    workflow_id: str | None = None
    trace_id: str
    session_id: str | None = None

    groundedness: GroundednessVerdict = Field(default_factory=GroundednessVerdict)
    security: SecurityVerdict = Field(default_factory=SecurityVerdict)
    tenant: TenantVerdict = Field(default_factory=TenantVerdict)
    tool: ToolVerdict = Field(default_factory=ToolVerdict)
    workflow: WorkflowVerdict = Field(default_factory=WorkflowVerdict)
    quality: QualityVerdict = Field(default_factory=QualityVerdict)
    finops: FinOpsVerdict = Field(default_factory=FinOpsVerdict)
    reflection: SelfReflectionVerdict = Field(default_factory=SelfReflectionVerdict)
    decision: JudgeDecision = Field(default_factory=JudgeDecision)

    metadata: dict[str, Any] = Field(default_factory=dict)

    def to_public_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
