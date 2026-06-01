"""Input context for Judge Layer evaluation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RetrievedChunk:
    id: str
    text: str
    score: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class JudgeEvaluationContext:
    tenant_id: str
    trace_id: str
    user_prompt: str
    llm_response: str
    user_id: str | None = None
    workflow_id: str | None = None
    session_id: str | None = None
    system_prompt: str | None = None
    retrieved_chunks: list[RetrievedChunk] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    model_used: str | None = None
    requires_rag: bool = False
    requires_tools: bool = False
    planned_tools: list[str] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    retry_count: int = 0
    workflow_steps: list[dict[str, Any]] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    security_flags: list[str] = field(default_factory=list)
    risk_level: str = "low"
    metadata: dict[str, Any] = field(default_factory=dict)
