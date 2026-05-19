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
    default_llm_model: str = Field(default="gpt-4o-mini", alias="DEFAULT_LLM_MODEL")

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
    rag_semantic_chunking: bool = Field(default=True, alias="RAG_SEMANTIC_CHUNKING")
    rag_context_compression_enabled: bool = Field(default=True, alias="RAG_CONTEXT_COMPRESSION_ENABLED")
    rag_embedding_cache_enabled: bool = Field(default=True, alias="RAG_EMBEDDING_CACHE_ENABLED")
    rag_embedding_cache_ttl_seconds: int = Field(default=3600, ge=60, le=86400, alias="RAG_EMBEDDING_CACHE_TTL_SECONDS")
    rag_default_chunk_chars: int = Field(default=900, ge=300, le=4000, alias="RAG_DEFAULT_CHUNK_CHARS")
    rag_default_chunk_overlap: int = Field(default=80, ge=0, le=300, alias="RAG_DEFAULT_CHUNK_OVERLAP")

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

    chat_images_enabled: bool = Field(default=True, alias="CHAT_IMAGES_ENABLED")
    chat_image_max_bytes: int = Field(default=5_242_880, ge=1024, le=20_971_520, alias="CHAT_IMAGE_MAX_BYTES")
    chat_image_max_count: int = Field(default=4, ge=1, le=8, alias="CHAT_IMAGE_MAX_COUNT")
    chat_image_vision_model: str = Field(default="gpt-4o-mini", alias="CHAT_IMAGE_VISION_MODEL")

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
