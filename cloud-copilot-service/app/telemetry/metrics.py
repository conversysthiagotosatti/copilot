"""Prometheus metrics registry and HTTP exposition."""

from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

CHAT_REQUESTS = Counter(
    "cloud_copilot_chat_requests_total",
    "Chat requests processed",
    labelnames=("outcome",),
)
CHAT_LATENCY = Histogram(
    "cloud_copilot_chat_latency_seconds",
    "End-to-end chat latency",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 8, 15, 30, 60),
)
RAG_QUERY_LATENCY = Histogram(
    "cloud_copilot_rag_query_latency_seconds",
    "RAG query API latency",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
RAG_RETRIEVAL_LATENCY = Histogram(
    "cloud_copilot_rag_retrieval_latency_seconds",
    "RAG retrieval phase in chat",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 8, 15),
)
LLM_LATENCY = Histogram(
    "cloud_copilot_llm_latency_seconds",
    "LLM completion latency",
    buckets=(0.25, 0.5, 1, 2, 3, 5, 8, 15, 30, 60),
)
CACHE_OPS = Counter(
    "cloud_copilot_cache_operations_total",
    "Cache get/set outcomes",
    labelnames=("layer", "result"),
)
RETRIEVAL_CACHE_OPS = Counter(
    "cloud_copilot_retrieval_cache_operations_total",
    "Retrieval cache hits by layer (exact, semantic, miss)",
    labelnames=("layer", "result"),
)
RETRIEVAL_CACHE_LATENCY = Histogram(
    "cloud_copilot_retrieval_cache_latency_seconds",
    "Retrieval cache lookup latency",
    labelnames=("result",),
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1),
)
REDIS_CACHE_LATENCY = Histogram(
    "cloud_copilot_redis_cache_latency_seconds",
    "Redis cache operation latency",
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2),
)
QDRANT_QUERIES_SAVED = Counter(
    "cloud_copilot_qdrant_queries_saved_total",
    "Vector searches avoided by retrieval cache hits",
)
RETRIEVAL_TOKENS_SAVED = Counter(
    "cloud_copilot_retrieval_tokens_saved_total",
    "Estimated characters/tokens saved via context compression in cache",
)
RETRIEVAL_CACHE_INVALIDATIONS = Counter(
    "cloud_copilot_retrieval_cache_invalidations_total",
    "Retrieval cache invalidation events",
)
RAG_PIPELINE_LATENCY = Histogram(
    "cloud_copilot_rag_pipeline_latency_seconds",
    "Full optimized RAG pipeline latency",
    buckets=(0.01, 0.05, 0.1, 0.2, 0.3, 0.5, 1, 2, 5),
)
RAG_RERANK_LATENCY = Histogram(
    "cloud_copilot_rag_rerank_latency_seconds",
    "Hybrid rerank phase latency",
    buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1),
)
RAG_EMBEDDING_LATENCY = Histogram(
    "cloud_copilot_rag_embedding_latency_seconds",
    "Query embedding latency",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
RAG_SIMILARITY_SCORE = Histogram(
    "cloud_copilot_rag_similarity_score",
    "Top chunk similarity scores",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RAG_CHUNKS_RETURNED = Histogram(
    "cloud_copilot_rag_chunks_returned",
    "Chunks returned to LLM after pipeline",
    buckets=(0, 1, 2, 3, 4, 5, 8, 10, 15),
)
RAG_TOKEN_REDUCTION = Histogram(
    "cloud_copilot_rag_token_reduction_ratio",
    "Context compression token reduction ratio",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RAG_EMPTY_RETRIEVALS = Counter(
    "cloud_copilot_rag_empty_retrievals_total",
    "Retrievals that returned zero chunks",
)
SEMANTIC_CACHE_REUSE = Counter(
    "cloud_copilot_semantic_cache_reuse_total",
    "Semantic cache reuse by tier",
    labelnames=("tier",),
)
SEMANTIC_SIMILARITY_SCORE = Histogram(
    "cloud_copilot_semantic_similarity_score",
    "Query similarity score on semantic cache hit",
    buckets=(0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0),
)
CONTEXT_COMPRESSION_RATIO = Histogram(
    "cloud_copilot_context_compression_ratio",
    "Enterprise context compression ratio achieved",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
PROMPT_TOKEN_REDUCTION = Histogram(
    "cloud_copilot_prompt_token_reduction_ratio",
    "Prompt minimization token reduction",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
CACHE_LAYER_HITS = Counter(
    "cloud_copilot_cache_layer_hits_total",
    "Retrieval cache hits by matching layer",
    labelnames=("layer",),
)
INTENT_CLUSTER_REUSE = Counter(
    "cloud_copilot_intent_cluster_reuse_total",
    "Intent cluster cache reuse",
    labelnames=("cluster_id",),
)
SEMANTIC_DEDUP_SAVINGS = Counter(
    "cloud_copilot_semantic_dedup_chunks_removed_total",
    "Chunks removed by semantic deduplication",
)
PROMPT_OVERFLOW_EVENTS = Counter(
    "cloud_copilot_prompt_overflow_events_total",
    "Prompt assembly exceeded token budget",
)
INTENT_CLASSIFICATION_LATENCY = Histogram(
    "cloud_copilot_intent_classification_latency_seconds",
    "Intent layer evaluation latency",
    buckets=(0.0005, 0.001, 0.002, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25),
)
INTENT_DISTRIBUTION = Counter(
    "cloud_copilot_intent_distribution_total",
    "Classified intents",
    labelnames=("intent",),
)
INTENT_RAG_AVOIDED = Counter(
    "cloud_copilot_intent_rag_avoided_total",
    "Chat turns where intent layer skipped RAG",
)
INTENT_SECURITY = Counter(
    "cloud_copilot_intent_security_total",
    "Security risk classifications",
    labelnames=("risk",),
)
INTENT_TOOL_ROUTING = Counter(
    "cloud_copilot_intent_tool_routing_total",
    "Tool routing decisions",
    labelnames=("tool",),
)
INTENT_WORKFLOW_ROUTING = Counter(
    "cloud_copilot_intent_workflow_routing_total",
    "Workflow routing decisions",
    labelnames=("workflow",),
)
INTENT_TOKENS_SAVED = Counter(
    "cloud_copilot_intent_tokens_saved_total",
    "Estimated tokens saved by intent optimization",
)
INTENT_BLOCKED = Counter(
    "cloud_copilot_intent_blocked_total",
    "Requests blocked by intent security engine",
)
INTENT_RETRIEVAL_SAVED = Counter(
    "cloud_copilot_intent_retrieval_saved_total",
    "Vector retrievals avoided by intent layer",
)
JUDGE_EXECUTIONS = Counter(
    "cloud_copilot_judge_executions_total",
    "Judge layer evaluations",
    labelnames=("tenant_id", "outcome"),
)
JUDGE_LATENCY = Histogram(
    "cloud_copilot_judge_latency_seconds",
    "Judge layer latency",
    labelnames=("tenant_id",),
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
JUDGE_HALLUCINATION_RISK = Histogram(
    "cloud_copilot_judge_hallucination_risk",
    "Hallucination risk score from judge",
    labelnames=("tenant_id",),
    buckets=(0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
JUDGE_GROUNDEDNESS = Histogram(
    "cloud_copilot_judge_groundedness_score",
    "Groundedness score from judge",
    labelnames=("tenant_id",),
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RAG_GOV_GENERATED_RATIO = Histogram(
    "cloud_copilot_rag_governance_generated_content_ratio",
    "Share of retrieved chunks flagged as AI-generated",
    buckets=(0.0, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0),
)
RAG_GOV_AUTHORITY_AVG = Histogram(
    "cloud_copilot_rag_governance_authority_avg",
    "Average authority_score of retrieved chunks",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RAG_GOV_GROUNDING_CAPABLE = Histogram(
    "cloud_copilot_rag_governance_grounding_capable_ratio",
    "Ratio of chunks eligible for technical grounding",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.5, 0.7, 0.85, 1.0),
)
RAG_GOV_RETRIEVAL_QUALITY = Histogram(
    "cloud_copilot_rag_governance_retrieval_quality",
    "Composite retrieval quality score",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RAG_GOV_SEMANTIC_OVERLAP = Histogram(
    "cloud_copilot_rag_governance_semantic_overlap",
    "Mean semantic similarity of retrieved chunks",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RAG_GOV_CHUNKS = Histogram(
    "cloud_copilot_rag_governance_chunks_returned",
    "Chunks after governance filters",
    buckets=(0, 1, 2, 3, 4, 5, 8, 10, 15),
)
RAG_GOV_SOURCE = Counter(
    "cloud_copilot_rag_governance_source_distribution_total",
    "Retrieved chunks by governance source",
    labelnames=("source",),
)
RAG_GOV_INTENT = Counter(
    "cloud_copilot_rag_governance_intent_total",
    "Governed retrievals by intent",
    labelnames=("intent",),
)
JUDGE_DECISIONS = Counter(
    "cloud_copilot_judge_decisions_total",
    "Judge outcomes (approved, blocked, regenerate)",
    labelnames=("decision",),
)
RUNTIME_CONTEXT_COMPRESSION = Histogram(
    "cloud_copilot_runtime_context_compression_ratio",
    "Enterprise pre-LLM context compression ratio",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RUNTIME_SEMANTIC_DEDUP = Counter(
    "cloud_copilot_runtime_semantic_dedup_chunks_removed_total",
    "Chunks removed by enterprise semantic deduplication",
)
RUNTIME_TOKEN_REDUCTION = Histogram(
    "cloud_copilot_runtime_token_reduction_ratio",
    "Token reduction from enterprise optimization",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RUNTIME_TOP_K = Histogram(
    "cloud_copilot_runtime_top_k_retrieve",
    "Retrieve top-k used after enterprise tuning",
    buckets=(1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20),
)
RUNTIME_LLM_K = Histogram(
    "cloud_copilot_runtime_top_k_llm",
    "LLM top-k after enterprise tuning",
    buckets=(1, 2, 3, 4, 5, 6, 8, 10, 12, 15),
)
RUNTIME_JUDGE_FAST = Histogram(
    "cloud_copilot_runtime_judge_fast_latency_seconds",
    "Fast judge path latency",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
RUNTIME_JUDGE_ASYNC = Counter(
    "cloud_copilot_runtime_judge_async_scheduled_total",
    "Deep judge evaluations scheduled async",
)
RUNTIME_REGENERATION = Counter(
    "cloud_copilot_runtime_regeneration_events_total",
    "Enterprise regeneration triggers",
    labelnames=("reason",),
)
RUNTIME_SEMANTIC_DEDUP_RATIO = Histogram(
    "cloud_copilot_runtime_semantic_deduplication_ratio",
    "Ratio of chunks removed by semantic dedup",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RUNTIME_RETRIEVAL_CACHE_OPS = Counter(
    "cloud_copilot_runtime_retrieval_cache_operations_total",
    "Enterprise retrieval cache hits/misses",
    labelnames=("layer", "result"),
)
RUNTIME_EMBEDDING_CACHE_OPS = Counter(
    "cloud_copilot_runtime_embedding_cache_operations_total",
    "Enterprise embedding cache hits/misses",
    labelnames=("result",),
)
RUNTIME_JUDGE_ASYNC_LATENCY = Histogram(
    "cloud_copilot_runtime_judge_async_latency_seconds",
    "Deep judge async evaluation latency",
    buckets=(0.1, 0.5, 1, 2, 5, 8, 12, 20, 30, 60),
)
CONTROLLED_ARCH_REASONING = Counter(
    "cloud_copilot_controlled_architecture_reasoning_usage_total",
    "Responses using controlled architectural reasoning mode",
)
CONTROLLED_PARTIAL_GROUNDING = Counter(
    "cloud_copilot_controlled_partial_grounding_total",
    "Partial grounding acceptances by response type",
    labelnames=("type",),
)
CONTROLLED_REASONING_ACCEPT = Counter(
    "cloud_copilot_controlled_reasoning_acceptance_total",
    "Hybrid reasoning approvals by response type",
    labelnames=("type",),
)
CONTROLLED_STRICT_BLOCK = Counter(
    "cloud_copilot_controlled_strict_blocks_total",
    "Strict factual blocks by response type",
    labelnames=("type",),
)
CONTROLLED_HYBRID_BLOCK = Counter(
    "cloud_copilot_controlled_hybrid_blocks_total",
    "Hybrid mode blocks by response type",
    labelnames=("type",),
)
CONTROLLED_CONFIDENCE = Counter(
    "cloud_copilot_controlled_confidence_distribution_total",
    "Confidence label distribution",
    labelnames=("confidence",),
)
CONTROLLED_GOV_TYPE = Counter(
    "cloud_copilot_controlled_governance_type_total",
    "Governance policy applied by response type",
    labelnames=("type",),
)
CONTROLLED_INFERENCE_RATIO = Histogram(
    "cloud_copilot_controlled_inference_ratio",
    "Ratio of inferred vs retrieved content",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RUNTIME_PERF_PIPELINE = Counter(
    "cloud_copilot_runtime_perf_pipeline_total",
    "Fast vs deep pipeline usage",
    labelnames=("mode",),
)
RUNTIME_PERF_CACHE = Counter(
    "cloud_copilot_runtime_perf_cache_operations_total",
    "Performance-layer cache tracking",
    labelnames=("layer", "result"),
)
RUNTIME_PERF_CONTEXT_REDUCTION = Histogram(
    "cloud_copilot_runtime_perf_context_reduction_ratio",
    "Context reduction from performance pipeline",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
RUNTIME_PERF_SEMANTIC = Histogram(
    "cloud_copilot_runtime_perf_semantic_processing_seconds",
    "Semantic processing time (fast judge v3, MMR, etc.)",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
RUNTIME_PERF_REGENERATION = Counter(
    "cloud_copilot_runtime_perf_regeneration_total",
    "Regeneration events under performance limits",
)


class MetricsRegistry:
    chat_requests = CHAT_REQUESTS
    chat_latency = CHAT_LATENCY
    rag_query_latency = RAG_QUERY_LATENCY
    rag_retrieval_latency = RAG_RETRIEVAL_LATENCY
    rag_pipeline_latency = RAG_PIPELINE_LATENCY
    rag_rerank_latency = RAG_RERANK_LATENCY
    rag_embedding_latency = RAG_EMBEDDING_LATENCY
    rag_similarity_score = RAG_SIMILARITY_SCORE
    rag_chunks_returned = RAG_CHUNKS_RETURNED
    rag_token_reduction = RAG_TOKEN_REDUCTION
    rag_empty_retrievals = RAG_EMPTY_RETRIEVALS
    llm_latency = LLM_LATENCY
    cache_ops = CACHE_OPS
    retrieval_cache_ops = RETRIEVAL_CACHE_OPS
    retrieval_cache_latency = RETRIEVAL_CACHE_LATENCY
    redis_cache_latency = REDIS_CACHE_LATENCY
    qdrant_queries_saved = QDRANT_QUERIES_SAVED
    retrieval_tokens_saved = RETRIEVAL_TOKENS_SAVED
    retrieval_cache_invalidations = RETRIEVAL_CACHE_INVALIDATIONS
    semantic_cache_reuse = SEMANTIC_CACHE_REUSE
    semantic_similarity_score = SEMANTIC_SIMILARITY_SCORE
    context_compression_ratio = CONTEXT_COMPRESSION_RATIO
    prompt_token_reduction = PROMPT_TOKEN_REDUCTION
    cache_layer_hits = CACHE_LAYER_HITS
    intent_cluster_reuse = INTENT_CLUSTER_REUSE
    semantic_dedup_savings = SEMANTIC_DEDUP_SAVINGS
    prompt_overflow_events = PROMPT_OVERFLOW_EVENTS
    intent_classification_latency = INTENT_CLASSIFICATION_LATENCY
    intent_distribution = INTENT_DISTRIBUTION
    intent_rag_avoided = INTENT_RAG_AVOIDED
    intent_security = INTENT_SECURITY
    intent_tool_routing = INTENT_TOOL_ROUTING
    intent_workflow_routing = INTENT_WORKFLOW_ROUTING
    intent_tokens_saved = INTENT_TOKENS_SAVED
    intent_blocked = INTENT_BLOCKED
    intent_retrieval_saved = INTENT_RETRIEVAL_SAVED
    judge_executions = JUDGE_EXECUTIONS
    judge_latency = JUDGE_LATENCY
    judge_hallucination_risk = JUDGE_HALLUCINATION_RISK
    judge_groundedness = JUDGE_GROUNDEDNESS
    rag_governance_generated_ratio = RAG_GOV_GENERATED_RATIO
    rag_governance_authority_avg = RAG_GOV_AUTHORITY_AVG
    rag_governance_grounding_capable_ratio = RAG_GOV_GROUNDING_CAPABLE
    rag_governance_retrieval_quality = RAG_GOV_RETRIEVAL_QUALITY
    rag_governance_semantic_overlap = RAG_GOV_SEMANTIC_OVERLAP
    rag_governance_chunks = RAG_GOV_CHUNKS
    rag_governance_source_distribution = RAG_GOV_SOURCE
    rag_governance_intent = RAG_GOV_INTENT
    judge_decisions = JUDGE_DECISIONS
    runtime_context_compression_ratio = RUNTIME_CONTEXT_COMPRESSION
    runtime_semantic_dedup_removed = RUNTIME_SEMANTIC_DEDUP
    runtime_token_reduction_ratio = RUNTIME_TOKEN_REDUCTION
    runtime_top_k_used = RUNTIME_TOP_K
    runtime_llm_k_used = RUNTIME_LLM_K
    runtime_judge_fast_latency = RUNTIME_JUDGE_FAST
    runtime_judge_async_scheduled = RUNTIME_JUDGE_ASYNC
    runtime_regeneration_events = RUNTIME_REGENERATION
    runtime_semantic_dedup_ratio = RUNTIME_SEMANTIC_DEDUP_RATIO
    runtime_retrieval_cache_ops = RUNTIME_RETRIEVAL_CACHE_OPS
    runtime_embedding_cache_ops = RUNTIME_EMBEDDING_CACHE_OPS
    runtime_judge_async_latency = RUNTIME_JUDGE_ASYNC_LATENCY
    controlled_architecture_reasoning_usage = CONTROLLED_ARCH_REASONING
    controlled_partial_grounding = CONTROLLED_PARTIAL_GROUNDING
    controlled_reasoning_acceptance = CONTROLLED_REASONING_ACCEPT
    controlled_strict_blocks = CONTROLLED_STRICT_BLOCK
    controlled_hybrid_blocks = CONTROLLED_HYBRID_BLOCK
    controlled_confidence_distribution = CONTROLLED_CONFIDENCE
    controlled_governance_type = CONTROLLED_GOV_TYPE
    controlled_inference_ratio = CONTROLLED_INFERENCE_RATIO
    runtime_perf_pipeline = RUNTIME_PERF_PIPELINE
    runtime_perf_cache_ops = RUNTIME_PERF_CACHE
    runtime_perf_context_reduction = RUNTIME_PERF_CONTEXT_REDUCTION
    runtime_perf_semantic_seconds = RUNTIME_PERF_SEMANTIC
    runtime_perf_regeneration = RUNTIME_PERF_REGENERATION

    @staticmethod
    def render_prometheus() -> tuple[bytes, str]:
        return generate_latest(), CONTENT_TYPE_LATEST


metrics_registry = MetricsRegistry()
