"""API request/response schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.telemetry.envelope import TelemetryEventType


class TelemetryIngestRequest(BaseModel):
    event_type: TelemetryEventType
    tenant_id: str
    trace_id: str
    user_id: str | None = None
    workflow_id: str | None = None
    session_id: str | None = None
    service: str = "cloud-copilot"
    severity: str = "info"
    payload: dict[str, Any] = Field(default_factory=dict)


class LlmMetricsIngest(BaseModel):
    tenant_id: str
    trace_id: str
    model: str
    latency_ms: float
    rag_latency_ms: float | None = None
    llm_latency_ms: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    outcome: str = "success"
    workflow_id: str | None = None
    session_id: str | None = None
    user_id: str | None = None
    hallucination: bool = False
    gated_reason: str | None = None
    rag_chunks_used: int = 0
    avg_similarity: float = 0.0
    citations: list[str] = Field(default_factory=list)
    reply_preview: str | None = None


class RagMetricsIngest(BaseModel):
    tenant_id: str
    trace_id: str
    collection: str
    latency_ms: float
    similarity_scores: list[float] = Field(default_factory=list)
    workflow_id: str | None = None
    session_id: str | None = None


class ToolMetricsIngest(BaseModel):
    tenant_id: str
    trace_id: str
    tool: str
    latency_ms: float
    success: bool = True
    workflow_id: str | None = None
    error: str | None = None


class WorkflowMetricsIngest(BaseModel):
    tenant_id: str
    trace_id: str
    workflow_id: str
    duration_ms: float
    success: bool = True
    failed_steps: int = 0
    retries: int = 0


class AgentMetricsIngest(BaseModel):
    tenant_id: str
    trace_id: str
    agent: str
    action: str = "run"
    latency_ms: float
    success: bool = True
    outcome: str | None = None
    service: str = "cloud-copilot"
    workflow_id: str | None = None
    session_id: str | None = None
    user_id: str | None = None
    amount: float | None = None
    cliente_id: int | None = None
    reply_preview: str | None = None
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SecurityScanRequest(BaseModel):
    tenant_id: str
    trace_id: str
    prompt: str
    user_id: str | None = None


class TenantHealthScore(BaseModel):
    tenant_id: str
    ai_health_score: float
    workflow_efficiency_score: float
    hallucination_rate: float
    avg_rag_similarity: float
    token_cost_usd_24h: float
    computed_at: datetime = Field(default_factory=datetime.utcnow)


class EventMinuteBucket(BaseModel):
    minute: str
    count: int


class RecentTelemetryRow(BaseModel):
    event_type: str
    trace_id: str
    severity: str
    service: str
    created_at: datetime
    preview: str | None = None
    processing_ms: float | None = None


class EventTimingPoint(BaseModel):
    """Tempo de processamento de um evento (para graficos por evento)."""

    created_at: datetime
    processing_ms: float
    trace_id: str | None = None


class RagLlmComparisonPoint(BaseModel):
    """RAG e LLM da mesma consulta (trace) para grafico comparativo."""

    created_at: datetime
    trace_id: str | None = None
    rag_processing_ms: float | None = None
    llm_processing_ms: float | None = None


class SecurityEventRow(BaseModel):
    event: str
    severity: str
    trace_id: str
    detail: str
    created_at: datetime


class TokenPriceRow(BaseModel):
    model_key: str
    display_name: str
    input_usd_per_1m: float
    output_usd_per_1m: float
    currency: str = "USD"
    active: bool = True
    effective_from: datetime | None = None
    effective_until: datetime | None = None


class CostedMessageRow(BaseModel):
    consulted_at: datetime
    llm_model: str
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float | None = None
    input_usd_per_1m: float | None = None
    output_usd_per_1m: float | None = None
    cliente_id: int


class LatencyPercentiles(BaseModel):
    p50_ms: float | None = None
    p95_ms: float | None = None
    p99_ms: float | None = None
    samples: int = 0


class LatencyMetricsBlock(BaseModel):
    llm: LatencyPercentiles = Field(default_factory=LatencyPercentiles)
    rag: LatencyPercentiles = Field(default_factory=LatencyPercentiles)
    tool: LatencyPercentiles = Field(default_factory=LatencyPercentiles)
    workflow: LatencyPercentiles = Field(default_factory=LatencyPercentiles)
    judge: LatencyPercentiles = Field(default_factory=LatencyPercentiles)
    agents: dict[str, LatencyPercentiles] = Field(default_factory=dict)


class JudgeRecentRow(BaseModel):
    created_at: datetime
    trace_id: str
    event_type: str
    final_score: float | None = None
    hallucination_risk: float | None = None
    groundedness_score: float | None = None
    blocked: bool = False
    approved: bool = True
    escalated: bool = False
    risk_level: str = "low"
    latency_ms: float | None = None
    preview: str | None = None


class JudgeMetricsBlock(BaseModel):
    """LLM-as-Judge governance aggregates for the live dashboard."""

    executions_total: int = 0
    approvals_total: int = 0
    blocks_total: int = 0
    escalations_total: int = 0
    block_rate: float = 0.0
    avg_final_score: float = 0.0
    avg_groundedness_score: float = 0.0
    avg_hallucination_risk: float = 0.0
    avg_latency_ms: float = 0.0
    tenant_violations: int = 0
    workflow_loops_detected: int = 0
    rag_usage_percent: float = 0.0
    retrieval_quality: float = 0.0
    recent: list[JudgeRecentRow] = Field(default_factory=list)


class PipelinePhaseMetric(BaseModel):
    phase: str
    label: str
    p50_ms: float | None = None
    p95_ms: float | None = None
    p99_ms: float | None = None
    samples: int = 0
    color: str = "#3d8bfd"


class PipelineLatencyBlock(BaseModel):
    """Decomposicao do tempo de resposta do copilot (passo a passo)."""

    phases: list[PipelinePhaseMetric] = Field(default_factory=list)
    total_p50_ms: float | None = None
    total_p95_ms: float | None = None
    metric_note: str = "Mediana (P50) por fase na ultima hora"


class LiveDashboardResponse(BaseModel):
    tenant_id: str
    date_from: datetime
    date_to: datetime
    period_label: str = "Últimos 7 dias"
    ai_health_score: float
    workflow_efficiency_score: float
    hallucination_rate: float
    events_in_period: int = 0
    events_last_hour: int
    events_last_24h: int
    llm_completions_1h: int
    agent_executions_1h: int = 0
    judge_executions_period: int = 0
    judge_metrics: JudgeMetricsBlock = Field(default_factory=JudgeMetricsBlock)
    judge_timings: list[EventTimingPoint] = Field(default_factory=list)
    input_tokens_1h: int
    output_tokens_1h: int
    rag_retrievals_1h: int
    security_events_24h: int
    security_events: list[SecurityEventRow] = Field(default_factory=list)
    token_prices: list[TokenPriceRow] = Field(default_factory=list)
    costed_messages: list[CostedMessageRow] = Field(default_factory=list)
    total_cost_usd_24h: float = 0.0
    events_by_type_1h: dict[str, int]
    events_per_minute: list[EventMinuteBucket]
    recent_events: list[RecentTelemetryRow]
    rag_retrieval_timings: list[EventTimingPoint] = Field(default_factory=list)
    llm_execution_timings: list[EventTimingPoint] = Field(default_factory=list)
    rag_llm_comparison: list[RagLlmComparisonPoint] = Field(default_factory=list)
    latency_1h: LatencyMetricsBlock = Field(default_factory=LatencyMetricsBlock)
    pipeline_latency_1h: PipelineLatencyBlock = Field(default_factory=PipelineLatencyBlock)
    prometheus: dict[str, float]
    refresh_seconds: int = 60
    computed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
