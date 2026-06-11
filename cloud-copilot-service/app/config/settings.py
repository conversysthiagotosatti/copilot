"""Application settings loaded from environment (12-factor)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Service
    app_name: str = Field(default="cloud-copilot-service")
    environment: Literal["local", "dev", "staging", "production"] = Field(
        default="local",
        alias="ENVIRONMENT",
    )
    debug: bool = Field(default=False, alias="DEBUG")
    api_v1_prefix: str = Field(default="/api/v1", alias="API_V1_PREFIX")

    # HTTP
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")

    # Security / JWT
    jwt_algorithm: str = Field(default="RS256", alias="JWT_ALGORITHM")
    jwt_audience: str | None = Field(default=None, alias="JWT_AUDIENCE")
    jwt_issuer: str | None = Field(default=None, alias="JWT_ISSUER")
    jwt_public_key_pem: SecretStr | None = Field(default=None, alias="JWT_PUBLIC_KEY_PEM")
    jwt_hs256_secret: SecretStr | None = Field(default=None, alias="JWT_HS256_SECRET")

    # CORS
    cors_origins: list[str] = Field(default_factory=list, alias="CORS_ORIGINS")

    # PostgreSQL (async)
    database_url: SecretStr = Field(
        default=SecretStr("postgresql+asyncpg://postgres:postgres@localhost:5432/cloud_copilot"),
        alias="DATABASE_URL",
    )
    db_pool_size: int = Field(default=10, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=20, alias="DB_MAX_OVERFLOW")
    db_echo: bool = Field(default=False, alias="DB_ECHO")
    chat_persistence_enabled: bool = Field(default=True, alias="CHAT_PERSISTENCE_ENABLED")
    marketplace_base_url: str | None = Field(
        default="http://127.0.0.1:8010",
        alias="MARKETPLACE_BASE_URL",
    )
    marketplace_chat_persist_url: str | None = Field(
        default=None,
        alias="MARKETPLACE_CHAT_PERSIST_URL",
    )
    marketplace_chat_persist_token: SecretStr | None = Field(
        default=None,
        alias="MARKETPLACE_CHAT_PERSIST_TOKEN",
    )
    credit_agent_enabled: bool = Field(default=True, alias="CREDIT_AGENT_ENABLED")
    machine_agent_enabled: bool = Field(default=True, alias="MACHINE_AGENT_ENABLED")
    conversys_api_base_url: str | None = Field(
        default="http://127.0.0.1:8000",
        alias="CONVERSYS_API_BASE_URL",
    )
    conversys_api_prefix: str = Field(default="/api/v1", alias="CONVERSYS_API_PREFIX")
    morpheus_api_base_url: str | None = Field(default=None, alias="MORPHEUS_API_BASE_URL")
    morpheus_api_token: SecretStr | None = Field(default=None, alias="MORPHEUS_API_TOKEN")
    default_cliente_id: int | None = Field(default=None, alias="DEFAULT_CLIENTE_ID")

    observability_enabled: bool = Field(default=True, alias="OBSERVABILITY_ENABLED")
    observability_base_url: str = Field(
        default="http://127.0.0.1:8030",
        alias="OBSERVABILITY_BASE_URL",
    )

    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    # Qdrant: local (QDRANT_PATH, 1 processo) | server (QDRANT_URL, recomendado em dev)
    qdrant_mode: Literal["auto", "local", "server"] = Field(
        default="auto",
        alias="QDRANT_MODE",
    )
    qdrant_url: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    qdrant_path: str | None = Field(default=None, alias="QDRANT_PATH")
    qdrant_api_key: SecretStr | None = Field(default=None, alias="QDRANT_API_KEY")
    qdrant_collection_prefix: str = Field(default="tenant", alias="QDRANT_COLLECTION_PREFIX")

    # LLM / agents
    openai_api_key: SecretStr | None = Field(default=None, alias="OPENAI_API_KEY")
    litellm_base_url: str | None = Field(default=None, alias="LITELLM_BASE_URL")
    # Override completo (opcional). Se vazio, usa COPILOT_LLM_PROVIDER + MODEL + VERSION.
    default_llm_model: str = Field(default="", alias="DEFAULT_LLM_MODEL")
    copilot_llm_provider: str = Field(default="openai", alias="COPILOT_LLM_PROVIDER")
    copilot_llm_model: str = Field(default="gpt-4o-mini", alias="COPILOT_LLM_MODEL")
    copilot_llm_version: str | None = Field(default=None, alias="COPILOT_LLM_VERSION")
    intent_llm_use_copilot_default: bool = Field(
        default=True,
        alias="INTENT_LLM_USE_COPILOT_DEFAULT",
        description="Quando true, todos os intents usam o mesmo modelo COPILOT_LLM_*",
    )

    # Kafka
    kafka_enabled: bool = Field(default=True, alias="KAFKA_ENABLED")
    kafka_bootstrap_servers: str = Field(
        default="localhost:9092",
        alias="KAFKA_BOOTSTRAP_SERVERS",
    )
    kafka_security_protocol: str = Field(default="PLAINTEXT", alias="KAFKA_SECURITY_PROTOCOL")
    kafka_client_id: str = Field(default="cloud-copilot-service", alias="KAFKA_CLIENT_ID")
    kafka_copilot_events_topic: str = Field(
        default="cloud-copilot.events",
        alias="KAFKA_COPILOT_EVENTS_TOPIC",
    )

    # Rate limiting (stub)
    rate_limit_enabled: bool = Field(default=True, alias="RATE_LIMIT_ENABLED")
    rate_limit_requests_per_minute: int = Field(default=120, alias="RATE_LIMIT_RPM")

    # RAG / hallucination guard
    rag_min_score: float = Field(default=0.35, alias="RAG_MIN_SCORE")
    rag_min_chunks: int = Field(default=1, alias="RAG_MIN_CHUNKS")
    # auto | openai_qdrant | stub
    rag_vector_backend: str = Field(default="auto", alias="RAG_VECTOR_BACKEND")
    rag_embedding_model: str = Field(default="text-embedding-3-large", alias="RAG_EMBEDDING_MODEL")
    rag_embedding_dimensions: int = Field(default=3072, alias="RAG_EMBEDDING_DIMENSIONS")
    rag_langchain_multi_query: bool = Field(default=False, alias="RAG_LANGCHAIN_MULTI_QUERY")
    rag_chat_multi_query: bool = Field(default=False, alias="RAG_CHAT_MULTI_QUERY")
    rag_retrieve_top_k: int = Field(default=10, ge=3, le=50, alias="RAG_RETRIEVE_TOP_K")
    rag_retrieve_top_k_max: int = Field(default=15, ge=5, le=50, alias="RAG_RETRIEVE_TOP_K_MAX")
    rag_llm_top_k: int = Field(default=4, ge=1, le=20, alias="RAG_LLM_TOP_K")
    rag_llm_top_k_max: int = Field(default=5, ge=1, le=20, alias="RAG_LLM_TOP_K_MAX")
    rag_parallel_collection_search: bool = Field(default=True, alias="RAG_PARALLEL_COLLECTION_SEARCH")
    rag_parallel_max_workers: int = Field(default=6, ge=1, le=16, alias="RAG_PARALLEL_MAX_WORKERS")
    rag_cache_ttl_seconds: int = Field(default=300, ge=0, le=86400, alias="RAG_CACHE_TTL_SECONDS")
    performance_cache_enabled: bool = Field(default=True, alias="PERFORMANCE_CACHE_ENABLED")
    rag_retrieval_cache_enabled: bool = Field(default=True, alias="RAG_RETRIEVAL_CACHE_ENABLED")
    rag_semantic_cache_enabled: bool = Field(default=True, alias="RAG_SEMANTIC_CACHE_ENABLED")
    rag_semantic_text_similarity: float = Field(
        default=0.85, ge=0.5, le=1.0, alias="RAG_SEMANTIC_TEXT_SIMILARITY"
    )
    rag_semantic_embedding_similarity: float = Field(
        default=0.85, ge=0.5, le=1.0, alias="RAG_SEMANTIC_EMBEDDING_SIMILARITY"
    )
    rag_semantic_exact_threshold: float = Field(
        default=0.95, ge=0.5, le=1.0, alias="RAG_SEMANTIC_EXACT_THRESHOLD"
    )
    rag_semantic_high_threshold: float = Field(
        default=0.90, ge=0.5, le=1.0, alias="RAG_SEMANTIC_HIGH_THRESHOLD"
    )
    rag_semantic_partial_threshold: float = Field(
        default=0.85, ge=0.5, le=1.0, alias="RAG_SEMANTIC_PARTIAL_THRESHOLD"
    )
    rag_semantic_intent_threshold: float = Field(
        default=0.80, ge=0.5, le=1.0, alias="RAG_SEMANTIC_INTENT_THRESHOLD"
    )
    rag_intent_clustering_enabled: bool = Field(
        default=True, alias="RAG_INTENT_CLUSTERING_ENABLED"
    )
    rag_dynamic_thresholds_enabled: bool = Field(
        default=True, alias="RAG_DYNAMIC_THRESHOLDS_ENABLED"
    )
    rag_token_budget_enabled: bool = Field(default=True, alias="RAG_TOKEN_BUDGET_ENABLED")
    rag_token_budget_rag_pct: int = Field(
        default=50, ge=10, le=80, alias="RAG_TOKEN_BUDGET_RAG_PCT"
    )
    rag_cache_warm_parallel: int = Field(
        default=3, ge=1, le=8, alias="RAG_CACHE_WARM_PARALLEL"
    )
    rag_ingest_max_file_mb: int = Field(default=100, ge=1, le=512, alias="RAG_INGEST_MAX_FILE_MB")
    rag_enterprise_compression_enabled: bool = Field(
        default=True, alias="RAG_ENTERPRISE_COMPRESSION_ENABLED"
    )
    rag_compression_target_ratio: float = Field(
        default=0.5, ge=0.1, le=0.9, alias="RAG_COMPRESSION_TARGET_RATIO"
    )
    rag_prompt_minimization_enabled: bool = Field(
        default=True, alias="RAG_PROMPT_MINIMIZATION_ENABLED"
    )
    rag_cache_warm_on_startup: bool = Field(default=False, alias="RAG_CACHE_WARM_ON_STARTUP")

    # Enterprise RAG pipeline
    rag_pipeline_enabled: bool = Field(default=True, alias="RAG_PIPELINE_ENABLED")
    rag_hybrid_enabled: bool = Field(default=True, alias="RAG_HYBRID_ENABLED")
    rag_hybrid_rrf_k: int = Field(default=60, ge=10, le=200, alias="RAG_HYBRID_RRF_K")
    rag_hybrid_keyword_weight: float = Field(default=0.35, ge=0.0, le=1.0, alias="RAG_HYBRID_KEYWORD_WEIGHT")
    rag_semantic_rerank_enabled: bool = Field(default=True, alias="RAG_SEMANTIC_RERANK_ENABLED")
    rag_semantic_rerank_weight: float = Field(default=0.55, ge=0.0, le=1.0, alias="RAG_SEMANTIC_RERANK_WEIGHT")
    rag_semantic_grounding_enabled: bool = Field(default=True, alias="RAG_SEMANTIC_GROUNDING_ENABLED")
    rag_semantic_support_threshold: float = Field(
        default=0.58,
        ge=0.35,
        le=0.99,
        alias="RAG_SEMANTIC_SUPPORT_THRESHOLD",
        description="Similaridade minima (coseno) para frase totalmente ancorada no RAG.",
    )
    rag_semantic_partial_threshold: float = Field(
        default=0.42,
        ge=0.25,
        le=0.95,
        alias="RAG_SEMANTIC_PARTIAL_THRESHOLD",
        description="Similaridade minima para ancoragem parcial (paráfrase).",
    )
    rag_grounding_hallucination_cap: float = Field(
        default=0.72,
        ge=0.3,
        le=1.0,
        alias="RAG_GROUNDING_HALLUCINATION_CAP",
        description="Teto de risco quando retrieval e similaridade media sao aceitaveis.",
    )
    rag_max_unsupported_sentences: int = Field(
        default=4, ge=0, le=20, alias="RAG_MAX_UNSUPPORTED_SENTENCES"
    )
    rag_grounding_cache_enabled: bool = Field(default=True, alias="RAG_GROUNDING_CACHE_ENABLED")
    rag_grounding_cache_ttl_seconds: int = Field(default=300, ge=0, alias="RAG_GROUNDING_CACHE_TTL_SECONDS")
    rag_grounded_mode_enabled: bool = Field(default=True, alias="RAG_GROUNDED_MODE_ENABLED")
    rag_force_retrieval_first: bool = Field(default=True, alias="RAG_FORCE_RETRIEVAL_FIRST")
    rag_semantic_chunking: bool = Field(default=True, alias="RAG_SEMANTIC_CHUNKING")
    rag_context_compression_enabled: bool = Field(default=True, alias="RAG_CONTEXT_COMPRESSION_ENABLED")
    rag_embedding_cache_enabled: bool = Field(default=True, alias="RAG_EMBEDDING_CACHE_ENABLED")
    rag_embedding_cache_ttl_seconds: int = Field(default=3600, ge=60, le=86400, alias="RAG_EMBEDDING_CACHE_TTL_SECONDS")
    rag_default_chunk_chars: int = Field(default=900, ge=300, le=4000, alias="RAG_DEFAULT_CHUNK_CHARS")
    rag_default_chunk_overlap: int = Field(default=80, ge=0, le=300, alias="RAG_DEFAULT_CHUNK_OVERLAP")

    # Premium RAG ingestion & retrieval
    rag_premium_ingest_enabled: bool = Field(default=True, alias="RAG_PREMIUM_INGEST_ENABLED")
    rag_premium_retrieval_enabled: bool = Field(default=True, alias="RAG_PREMIUM_RETRIEVAL_ENABLED")
    rag_premium_hierarchical_retrieval: bool = Field(
        default=True, alias="RAG_PREMIUM_HIERARCHICAL_RETRIEVAL"
    )
    rag_premium_index_parents: bool = Field(default=True, alias="RAG_PREMIUM_INDEX_PARENTS")
    rag_semantic_chunk_similarity_threshold: float = Field(
        default=0.82, ge=0.5, le=0.99, alias="RAG_SEMANTIC_CHUNK_SIMILARITY_THRESHOLD"
    )
    rag_premium_parent_min_chars: int = Field(
        default=6000, ge=1000, le=50000, alias="RAG_PREMIUM_PARENT_MIN_CHARS"
    )
    rag_premium_parent_max_chars: int = Field(
        default=20000, ge=2000, le=80000, alias="RAG_PREMIUM_PARENT_MAX_CHARS"
    )
    rag_premium_child_min_chars: int = Field(
        default=900, ge=200, le=8000, alias="RAG_PREMIUM_CHILD_MIN_CHARS"
    )
    rag_premium_child_max_chars: int = Field(
        default=2800, ge=400, le=12000, alias="RAG_PREMIUM_CHILD_MAX_CHARS"
    )
    rag_embedding_provider: str = Field(default="openai", alias="RAG_EMBEDDING_PROVIDER")
    rag_cross_encoder_rerank_enabled: bool = Field(
        default=False, alias="RAG_CROSS_ENCODER_RERANK_ENABLED"
    )
    rag_cross_encoder_model: str = Field(
        default="BAAI/bge-reranker-base", alias="RAG_CROSS_ENCODER_MODEL"
    )
    rag_premium_semantic_compression: bool = Field(
        default=True, alias="RAG_PREMIUM_SEMANTIC_COMPRESSION"
    )

    # Enterprise RAG governance (knowledge isolation, authority ranking, grounding-only)
    rag_governance_enabled: bool = Field(default=True, alias="RAG_GOVERNANCE_ENABLED")
    rag_grounding_only_mode_enabled: bool = Field(
        default=True, alias="RAG_GROUNDING_ONLY_MODE_ENABLED"
    )
    rag_governance_groundedness_minimum: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        alias="RAG_GOVERNANCE_GROUNDEDNESS_MINIMUM",
        description="Judge block/regenerate threshold when governance is enabled.",
    )
    rag_governance_hallucination_maximum: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        alias="RAG_GOVERNANCE_HALLUCINATION_MAXIMUM",
        description="Judge block threshold when governance is enabled.",
    )
    rag_governance_groundedness_trigger: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        alias="RAG_GOVERNANCE_GROUNDEDNESS_TRIGGER",
        description="Activate grounding-only retrieval when runtime score below this.",
    )
    rag_governance_hallucination_trigger: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        alias="RAG_GOVERNANCE_HALLUCINATION_TRIGGER",
    )

    # Enterprise runtime optimization (incremental layer — backward compatible)
    runtime_enterprise_optimization_enabled: bool = Field(
        default=True, alias="RUNTIME_ENTERPRISE_OPTIMIZATION_ENABLED"
    )
    runtime_dynamic_top_k_enabled: bool = Field(default=True, alias="RUNTIME_DYNAMIC_TOP_K_ENABLED")
    runtime_query_expansion_enabled: bool = Field(default=True, alias="RUNTIME_QUERY_EXPANSION_ENABLED")
    runtime_semantic_dedup_enabled: bool = Field(default=True, alias="RUNTIME_SEMANTIC_DEDUP_ENABLED")
    runtime_dedup_jaccard_threshold: float = Field(
        default=0.72, ge=0.5, le=0.95, alias="RUNTIME_DEDUP_JACCARD_THRESHOLD"
    )
    runtime_pre_llm_compression_enabled: bool = Field(
        default=True, alias="RUNTIME_PRE_LLM_COMPRESSION_ENABLED"
    )
    runtime_compression_target_ratio: float = Field(
        default=0.45, ge=0.1, le=0.9, alias="RUNTIME_COMPRESSION_TARGET_RATIO"
    )
    runtime_async_deep_judge_enabled: bool = Field(
        default=True, alias="RUNTIME_ASYNC_DEEP_JUDGE_ENABLED"
    )
    runtime_hard_enforcement_enabled: bool = Field(
        default=True, alias="RUNTIME_HARD_ENFORCEMENT_ENABLED"
    )
    runtime_low_confidence_mode_enabled: bool = Field(
        default=True, alias="RUNTIME_LOW_CONFIDENCE_MODE_ENABLED"
    )
    runtime_source_attribution_enabled: bool = Field(
        default=True, alias="RUNTIME_SOURCE_ATTRIBUTION_ENABLED"
    )
    runtime_min_retrieval_quality: float = Field(
        default=0.5, ge=0.0, le=1.0, alias="RUNTIME_MIN_RETRIEVAL_QUALITY"
    )
    runtime_optimized_chunk_chars: int = Field(
        default=450,
        ge=200,
        le=1200,
        alias="RUNTIME_OPTIMIZED_CHUNK_CHARS",
        description="Target chunk size for new premium ingests when RUNTIME_OPTIMIZED_CHUNKING=true.",
    )
    runtime_optimized_chunk_overlap: int = Field(
        default=50, ge=0, le=200, alias="RUNTIME_OPTIMIZED_CHUNK_OVERLAP"
    )
    runtime_optimized_chunking_on_ingest: bool = Field(
        default=False,
        alias="RUNTIME_OPTIMIZED_CHUNKING_ON_INGEST",
        description="When true, new ingests use smaller chunks (does not reindex existing).",
    )

    # Controlled Enterprise Reasoning RAG (architecture-aware governance, reduces overblocking)
    controlled_reasoning_enabled: bool = Field(
        default=True, alias="CONTROLLED_REASONING_ENABLED"
    )
    controlled_reasoning_append_footer: bool = Field(
        default=False,
        alias="CONTROLLED_REASONING_APPEND_FOOTER",
        description="Se false, não anexa rodapé de governança visível na resposta.",
    )

    # Runtime performance (fast/deep pipelines — latency optimization)
    runtime_performance_enabled: bool = Field(default=True, alias="RUNTIME_PERFORMANCE_ENABLED")
    runtime_perf_deep_judge_on_demand: bool = Field(
        default=True, alias="RUNTIME_PERF_DEEP_JUDGE_ON_DEMAND"
    )
    runtime_perf_deep_judge_grounding_trigger: float = Field(
        default=0.55, ge=0.0, le=1.0, alias="RUNTIME_PERF_DEEP_JUDGE_GROUNDING_TRIGGER"
    )
    runtime_perf_deep_judge_hallucination_trigger: float = Field(
        default=0.35, ge=0.0, le=1.0, alias="RUNTIME_PERF_DEEP_JUDGE_HALLUCINATION_TRIGGER"
    )
    runtime_perf_fast_max_chunks: int = Field(default=4, ge=2, le=10, alias="RUNTIME_PERF_FAST_MAX_CHUNKS")
    runtime_perf_fast_max_tokens: int = Field(
        default=4000, ge=1000, le=16000, alias="RUNTIME_PERF_FAST_MAX_TOKENS"
    )
    runtime_perf_deep_max_chunks: int = Field(default=6, ge=3, le=15, alias="RUNTIME_PERF_DEEP_MAX_CHUNKS")
    runtime_perf_max_regenerations: int = Field(
        default=1, ge=0, le=2, alias="RUNTIME_PERF_MAX_REGENERATIONS"
    )

    # Qdrant HNSW / indexing
    rag_qdrant_hnsw_m: int = Field(default=16, ge=4, le=64, alias="RAG_QDRANT_HNSW_M")
    rag_qdrant_ef_construct: int = Field(default=100, ge=50, le=512, alias="RAG_QDRANT_EF_CONSTRUCT")
    rag_qdrant_hnsw_ef: int = Field(default=64, ge=16, le=512, alias="RAG_QDRANT_HNSW_EF")
    rag_qdrant_full_scan_threshold: int = Field(default=10000, alias="RAG_QDRANT_FULL_SCAN_THRESHOLD")
    rag_qdrant_exact_search: bool = Field(default=False, alias="RAG_QDRANT_EXACT_SEARCH")
    rag_qdrant_optimize_on_access: bool = Field(default=True, alias="RAG_QDRANT_OPTIMIZE_ON_ACCESS")
    rag_qdrant_quantization_enabled: bool = Field(default=False, alias="RAG_QDRANT_QUANTIZATION_ENABLED")
    rag_qdrant_vectors_on_disk: bool = Field(default=False, alias="RAG_QDRANT_VECTORS_ON_DISK")
    rag_qdrant_payload_on_disk: bool = Field(default=True, alias="RAG_QDRANT_PAYLOAD_ON_DISK")

    prompt_max_rag_chars: int = Field(default=6000, ge=500, le=50000, alias="PROMPT_MAX_RAG_CHARS")
    prompt_max_total_tokens: int = Field(default=12000, ge=1000, le=128000, alias="PROMPT_MAX_TOTAL_TOKENS")
    llm_max_output_tokens: int = Field(default=2048, ge=256, le=16384, alias="LLM_MAX_OUTPUT_TOKENS")
    llm_request_timeout_seconds: int = Field(default=120, ge=10, le=600, alias="LLM_REQUEST_TIMEOUT_SECONDS")

    background_persistence_enabled: bool = Field(default=True, alias="BACKGROUND_PERSISTENCE_ENABLED")
    kafka_fire_and_forget: bool = Field(default=True, alias="KAFKA_FIRE_AND_FORGET")
    chat_streaming_enabled: bool = Field(default=True, alias="CHAT_STREAMING_ENABLED")

    # Fine-tuning (OpenAI + exemplos no marketplace)
    fine_tuning_enabled: bool = Field(default=True, alias="FINE_TUNING_ENABLED")
    fine_tuning_use_active_model: bool = Field(default=True, alias="FINE_TUNING_USE_ACTIVE_MODEL")
    fine_tuning_base_model: str = Field(
        default="gpt-4o-mini-2024-07-18",
        alias="FINE_TUNING_BASE_MODEL",
    )
    fine_tuning_min_examples: int = Field(default=10, ge=1, le=10000, alias="FINE_TUNING_MIN_EXAMPLES")

    # Intent Layer (AI Runtime brain)
    intent_layer_enabled: bool = Field(default=True, alias="INTENT_LAYER_ENABLED")
    intent_model_small_talk: str = Field(default="gpt-4o-mini", alias="INTENT_MODEL_SMALL_TALK")
    intent_model_general: str = Field(default="gpt-4o-mini", alias="INTENT_MODEL_GENERAL")
    intent_model_rag: str = Field(default="gpt-4o-mini", alias="INTENT_MODEL_RAG")
    intent_model_tools: str = Field(default="gpt-4o-mini", alias="INTENT_MODEL_TOOLS")
    intent_model_workflow: str = Field(default="gpt-4o", alias="INTENT_MODEL_WORKFLOW")
    intent_model_reasoning: str = Field(default="gpt-4o", alias="INTENT_MODEL_REASONING")
    intent_model_security: str = Field(default="gpt-4o-mini", alias="INTENT_MODEL_SECURITY")
    intent_workflow_async_enabled: bool = Field(
        default=True, alias="INTENT_WORKFLOW_ASYNC_ENABLED"
    )

    # Judge Layer (LLM-as-Judge governance)
    judge_layer_enabled: bool = Field(default=True, alias="JUDGE_LAYER_ENABLED")
    judge_persist_enabled: bool = Field(default=True, alias="JUDGE_PERSIST_ENABLED")
    judge_cache_enabled: bool = Field(default=True, alias="JUDGE_CACHE_ENABLED")
    judge_cache_ttl_seconds: int = Field(default=300, ge=0, alias="JUDGE_CACHE_TTL_SECONDS")
    judge_model: str = Field(default="gpt-4o-mini", alias="JUDGE_MODEL")
    judge_use_llm_deep: bool = Field(default=False, alias="JUDGE_USE_LLM_DEEP")
    judge_groundedness_minimum: float = Field(
        default=0.42,
        ge=0.0,
        le=1.0,
        alias="JUDGE_GROUNDEDNESS_MINIMUM",
        description="Minimo de groundedness para bloquear (ancoragem semantica, nao literal).",
    )
    judge_hallucination_maximum: float = Field(
        default=0.68,
        ge=0.0,
        le=1.0,
        alias="JUDGE_HALLUCINATION_MAXIMUM",
        description="Bloqueio apenas quando risco de desancoragem supera este valor.",
    )
    judge_quality_minimum: float = Field(default=0.60, alias="JUDGE_QUALITY_MINIMUM")
    judge_workflow_efficiency_minimum: float = Field(default=0.50, alias="JUDGE_WORKFLOW_EFFICIENCY_MINIMUM")
    judge_token_efficiency_minimum: float = Field(default=0.40, alias="JUDGE_TOKEN_EFFICIENCY_MINIMUM")
    judge_final_score_minimum: float = Field(default=0.70, alias="JUDGE_FINAL_SCORE_MINIMUM")
    judge_security_risk_maximum: str = Field(default="medium", alias="JUDGE_SECURITY_RISK_MAXIMUM")
    judge_block_prompt_injection: bool = Field(default=True, alias="JUDGE_BLOCK_PROMPT_INJECTION")
    judge_block_tenant_violation: bool = Field(default=True, alias="JUDGE_BLOCK_TENANT_VIOLATION")
    judge_block_unsafe_tool: bool = Field(default=True, alias="JUDGE_BLOCK_UNSAFE_TOOL")
    judge_block_workflow_loop: bool = Field(default=True, alias="JUDGE_BLOCK_WORKFLOW_LOOP")
    judge_block_credential_exposure: bool = Field(default=True, alias="JUDGE_BLOCK_CREDENTIAL_EXPOSURE")
    judge_escalate_on_high_risk: bool = Field(default=True, alias="JUDGE_ESCALATE_ON_HIGH_RISK")
    judge_regenerate_on_low_groundedness: bool = Field(
        default=True, alias="JUDGE_REGENERATE_ON_LOW_GROUNDEDNESS"
    )

    # Agent runtime (LangGraph)
    agent_runtime_enabled: bool = Field(default=True, alias="AGENT_RUNTIME_ENABLED")
    celery_enabled: bool = Field(default=False, alias="CELERY_ENABLED")
    celery_broker_url: str = Field(
        default="redis://localhost:6379/1",
        alias="CELERY_BROKER_URL",
    )
    celery_result_backend: str = Field(
        default="redis://localhost:6379/2",
        alias="CELERY_RESULT_BACKEND",
    )

    chat_images_enabled: bool = Field(default=True, alias="CHAT_IMAGES_ENABLED")
    chat_image_max_bytes: int = Field(default=5_242_880, ge=1024, le=20_971_520, alias="CHAT_IMAGE_MAX_BYTES")
    chat_image_max_count: int = Field(default=4, ge=1, le=8, alias="CHAT_IMAGE_MAX_COUNT")
    chat_image_vision_model: str = Field(default="gpt-4o-mini", alias="CHAT_IMAGE_VISION_MODEL")
    chat_image_vision_use_copilot_llm: bool = Field(
        default=True,
        alias="CHAT_IMAGE_VISION_USE_COPILOT_LLM",
    )

    chat_documents_enabled: bool = Field(default=True, alias="CHAT_DOCUMENTS_ENABLED")
    chat_document_max_bytes: int = Field(
        default=15_728_640,
        ge=1024,
        le=52_428_800,
        alias="CHAT_DOCUMENT_MAX_BYTES",
        description="15 MB default per file",
    )
    chat_document_max_count: int = Field(default=3, ge=1, le=5, alias="CHAT_DOCUMENT_MAX_COUNT")
    chat_document_max_chars_per_file: int = Field(
        default=24_000, ge=2000, le=120_000, alias="CHAT_DOCUMENT_MAX_CHARS_PER_FILE"
    )
    chat_document_max_chars_total: int = Field(
        default=48_000, ge=4000, le=200_000, alias="CHAT_DOCUMENT_MAX_CHARS_TOTAL"
    )

    chat_response_language_align_enabled: bool = Field(
        default=True,
        alias="CHAT_RESPONSE_LANGUAGE_ALIGN_ENABLED",
        description="Traduz a resposta pós-geração quando o idioma difere da pergunta.",
    )
    chat_response_language_model: str = Field(
        default="",
        alias="CHAT_RESPONSE_LANGUAGE_MODEL",
        description="Modelo para tradução (vazio = mesmo modelo do chat).",
    )
    chat_expose_judge_to_client: bool = Field(
        default=False,
        alias="CHAT_EXPOSE_JUDGE_TO_CLIENT",
        description="Se true, inclui objeto judge na API de chat (dev/diagnóstico).",
    )

    # OpenTelemetry
    otel_enabled: bool = Field(default=False, alias="OTEL_ENABLED")
    otel_service_name: str = Field(default="cloud-copilot-service", alias="OTEL_SERVICE_NAME")
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None,
        alias="OTEL_EXPORTER_OTLP_ENDPOINT",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v or []


@lru_cache
def get_settings() -> Settings:
    return Settings()
