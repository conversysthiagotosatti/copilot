"""Structured intent layer output schemas."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class EnterpriseIntent(StrEnum):
    general_knowledge = "general_knowledge"
    rag_required = "rag_required"
    tool_execution = "tool_execution"
    security_suspicious = "security_suspicious"
    workflow = "workflow"
    small_talk = "small_talk"
    reasoning = "reasoning"


class SecurityRisk(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class ExecutionPriority(StrEnum):
    low = "low"
    normal = "normal"
    high = "high"


class IntentClassification(BaseModel):
    """Primary classifier output."""

    intent: EnterpriseIntent
    confidence: float = Field(ge=0.0, le=1.0)
    secondary_intents: list[EnterpriseIntent] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)
    retrieval_intent: str | None = None
    complexity: float = Field(default=0.0, ge=0.0, le=1.0)


class SecurityClassification(BaseModel):
    risk: SecurityRisk = SecurityRisk.low
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    threats: list[str] = Field(default_factory=list)
    blocked: bool = False
    restricted: bool = False


class RuntimeRoutePlan(BaseModel):
    """Full routing decision consumed by ChatOrchestrator."""

    intent: EnterpriseIntent
    confidence: float
    secondary_intents: list[EnterpriseIntent] = Field(default_factory=list)

    requires_rag: bool = False
    requires_tools: bool = False
    requires_workflow: bool = False
    requires_approval: bool = False

    security_risk: SecurityRisk = SecurityRisk.low
    security_threats: list[str] = Field(default_factory=list)
    blocked: bool = False
    block_reason: str | None = None

    recommended_model: str | None = None
    priority: ExecutionPriority = ExecutionPriority.normal

    retrieval_necessity_score: float = Field(default=0.0, ge=0.0, le=1.0)
    estimated_tokens_saved: int = 0
    rag_top_k_hint: int | None = None
    prompt_max_tokens_hint: int | None = None
    skip_heavy_context: bool = False

    suggested_tools: list[str] = Field(default_factory=list)
    workflow_id: str | None = None

    latency_budget_ms: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "intent": self.intent.value,
            "confidence": round(self.confidence, 4),
            "requires_rag": self.requires_rag,
            "requires_tools": self.requires_tools,
            "requires_workflow": self.requires_workflow,
            "security_risk": self.security_risk.value,
            "recommended_model": self.recommended_model,
            "priority": self.priority.value,
            "retrieval_necessity_score": round(self.retrieval_necessity_score, 4),
            "estimated_tokens_saved": self.estimated_tokens_saved,
            "secondary_intents": [i.value for i in self.secondary_intents],
            "suggested_tools": self.suggested_tools,
            "workflow_id": self.workflow_id,
        }
