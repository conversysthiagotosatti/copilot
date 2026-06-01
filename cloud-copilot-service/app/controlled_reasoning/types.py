"""Types for Controlled Enterprise Reasoning RAG."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

ResponseType = Literal[
    "factual",
    "architecture",
    "sizing",
    "recommendation",
    "troubleshooting",
    "operational",
    "best_practice",
]

ConfidenceLabel = Literal[
    "fully_grounded",
    "partially_grounded",
    "inferred_architecture",
    "estimated_sizing",
    "recommendation",
    "assumption",
]

StatementType = Literal[
    "retrieved",
    "assumption",
    "inferred",
    "estimated",
    "recommended",
]


class HallucinationTier(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class GovernancePolicy(BaseModel):
    groundedness_min: float = Field(ge=0.0, le=1.0)
    hallucination_max: float = Field(ge=0.0, le=1.0)
    allow_reasoning: bool = False
    strict_grounding: bool = True
    partial_grounding_min: float = Field(default=0.45, ge=0.0, le=1.0)
