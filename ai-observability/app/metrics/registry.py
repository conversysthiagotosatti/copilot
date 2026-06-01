"""Prometheus metrics registry — tenant-labeled where applicable."""

from prometheus_client import Counter, Gauge, Histogram

# LLM
LLM_REQUESTS = Counter(
    "ai_llm_requests_total",
    "LLM completions",
    ["tenant_id", "model", "outcome"],
)
LLM_LATENCY = Histogram(
    "ai_llm_latency_seconds",
    "LLM latency",
    ["tenant_id", "model"],
    buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
)
LLM_INPUT_TOKENS = Counter("ai_llm_input_tokens_total", "Input tokens", ["tenant_id", "model"])
LLM_OUTPUT_TOKENS = Counter("ai_llm_output_tokens_total", "Output tokens", ["tenant_id", "model"])
LLM_FAILURES = Counter("ai_llm_failures_total", "LLM failures", ["tenant_id", "model", "reason"])
HALLUCINATION_RATE = Counter(
    "ai_hallucination_detected_total",
    "Hallucination signals",
    ["tenant_id", "model"],
)
REFUSAL_RATE = Counter("ai_refusal_total", "Refusals", ["tenant_id", "model"])
FALLBACK_RATE = Counter("ai_fallback_total", "Fallbacks", ["tenant_id", "model"])

# RAG
RAG_RETRIEVAL_LATENCY = Histogram(
    "ai_rag_retrieval_latency_seconds",
    "RAG retrieval latency",
    ["tenant_id", "collection"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
RAG_SIMILARITY = Histogram(
    "ai_rag_similarity_score",
    "RAG similarity scores",
    ["tenant_id", "collection"],
    buckets=(0.1, 0.25, 0.35, 0.5, 0.65, 0.75, 0.85, 0.95, 1.0),
)
RAG_EMPTY_RETRIEVALS = Counter(
    "ai_rag_empty_retrievals_total",
    "Empty RAG results",
    ["tenant_id", "collection"],
)
RAG_FAILURES = Counter("ai_rag_failures_total", "RAG failures", ["tenant_id", "collection"])

# Agents / workflows
ACTIVE_AGENTS = Gauge("ai_active_agents", "Active agents", ["tenant_id", "workflow_id"])
WORKFLOW_DURATION = Histogram(
    "ai_workflow_duration_seconds",
    "Workflow duration",
    ["tenant_id", "workflow_id", "outcome"],
    buckets=(0.5, 1, 2, 5, 10, 30, 60, 120, 300),
)
WORKFLOW_RETRIES = Counter("ai_workflow_retries_total", "Workflow retries", ["tenant_id", "workflow_id"])
WORKFLOW_LOOPS = Counter("ai_workflow_loops_detected_total", "Loop detections", ["tenant_id", "workflow_id"])

# Tools
TOOL_EXECUTIONS = Counter(
    "ai_tool_executions_total",
    "Tool runs",
    ["tenant_id", "tool", "outcome"],
)
TOOL_LATENCY = Histogram(
    "ai_tool_latency_seconds",
    "Tool latency",
    ["tenant_id", "tool"],
    buckets=(0.1, 0.5, 1, 2, 5, 10, 30, 120),
)

# Agents (credit_agent, runtime nodes, …)
AGENT_EXECUTIONS = Counter(
    "ai_agent_executions_total",
    "Agent runs",
    ["tenant_id", "agent", "outcome"],
)
AGENT_LATENCY = Histogram(
    "ai_agent_latency_seconds",
    "Agent execution latency",
    ["tenant_id", "agent"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)

# Judge Layer (LLM-as-Judge)
JUDGE_EXECUTIONS = Counter(
    "ai_judge_executions_total",
    "Judge layer evaluations",
    ["tenant_id", "outcome"],
)
JUDGE_LATENCY = Histogram(
    "ai_judge_latency_seconds",
    "Judge layer latency",
    ["tenant_id"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
JUDGE_HALLUCINATION_RISK = Histogram(
    "ai_judge_hallucination_risk",
    "Judge hallucination risk score",
    ["tenant_id"],
    buckets=(0.05, 0.1, 0.2, 0.35, 0.5, 0.65, 0.8, 0.95, 1.0),
)
JUDGE_GROUNDEDNESS = Histogram(
    "ai_judge_groundedness_score",
    "Judge groundedness score",
    ["tenant_id"],
    buckets=(0.2, 0.4, 0.55, 0.7, 0.8, 0.9, 0.95, 1.0),
)

# Security
SECURITY_EVENTS = Counter(
    "ai_security_events_total",
    "Security events",
    ["tenant_id", "severity", "event"],
)

# FinOps
TOKEN_COST_USD = Counter("ai_token_cost_usd_total", "Estimated token cost USD", ["tenant_id", "model", "kind"])
TENANT_COST_USD = Counter("ai_tenant_cost_usd_total", "Tenant cost USD", ["tenant_id"])

# Infra
HTTP_REQUESTS = Counter(
    "ai_observability_http_requests_total",
    "HTTP requests",
    ["method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "ai_observability_http_latency_seconds",
    "HTTP latency",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2),
)
KAFKA_EVENTS = Counter("ai_kafka_events_total", "Kafka telemetry events", ["topic", "event_type"])


class MetricsRegistry:
    llm_requests = LLM_REQUESTS
    llm_latency = LLM_LATENCY
    llm_input_tokens = LLM_INPUT_TOKENS
    llm_output_tokens = LLM_OUTPUT_TOKENS
    llm_failures = LLM_FAILURES
    hallucination = HALLUCINATION_RATE
    rag_retrieval_latency = RAG_RETRIEVAL_LATENCY
    rag_similarity = RAG_SIMILARITY
    rag_empty = RAG_EMPTY_RETRIEVALS
    workflow_duration = WORKFLOW_DURATION
    workflow_loops = WORKFLOW_LOOPS
    tool_executions = TOOL_EXECUTIONS
    tool_latency = TOOL_LATENCY
    agent_executions = AGENT_EXECUTIONS
    agent_latency = AGENT_LATENCY
    judge_executions = JUDGE_EXECUTIONS
    judge_latency = JUDGE_LATENCY
    judge_hallucination_risk = JUDGE_HALLUCINATION_RISK
    judge_groundedness = JUDGE_GROUNDEDNESS
    security_events = SECURITY_EVENTS
    token_cost = TOKEN_COST_USD
    http_requests = HTTP_REQUESTS
    http_latency = HTTP_LATENCY
    kafka_events = KAFKA_EVENTS


metrics = MetricsRegistry()
