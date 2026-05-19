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

    @staticmethod
    def render_prometheus() -> tuple[bytes, str]:
        return generate_latest(), CONTENT_TYPE_LATEST


metrics_registry = MetricsRegistry()
