"""Application settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = Field(default="ai-observability", alias="APP_NAME")
    environment: Literal["local", "dev", "staging", "production"] = Field(default="local", alias="ENVIRONMENT")
    debug: bool = Field(default=False, alias="DEBUG")
    api_v1_prefix: str = Field(default="/api/v1", alias="API_V1_PREFIX")
    host: str = Field(default="127.0.0.1", alias="HOST")
    port: int = Field(default=8030, alias="PORT")

    database_url: SecretStr = Field(
        default=SecretStr("postgresql+asyncpg://postgres:123@127.0.0.1:5432/ai_observability"),
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://127.0.0.1:6379/2", alias="REDIS_URL")

    kafka_enabled: bool = Field(default=True, alias="KAFKA_ENABLED")
    kafka_bootstrap_servers: str = Field(default="127.0.0.1:19092", alias="KAFKA_BOOTSTRAP_SERVERS")
    kafka_telemetry_topic: str = Field(default="ai.telemetry.events", alias="KAFKA_TELEMETRY_TOPIC")
    kafka_consumer_group: str = Field(default="ai-observability", alias="KAFKA_CONSUMER_GROUP")

    jaeger_agent_host: str = Field(default="127.0.0.1", alias="JAEGER_AGENT_HOST")
    jaeger_agent_port: int = Field(default=6831, alias="JAEGER_AGENT_PORT")
    jaeger_collector_url: str = Field(
        default="http://127.0.0.1:14268/api/traces",
        alias="JAEGER_COLLECTOR_URL",
    )
    jaeger_enabled: bool = Field(default=True, alias="JAEGER_ENABLED")

    loki_url: str = Field(default="http://127.0.0.1:3100/loki/api/v1/push", alias="LOKI_URL")
    loki_enabled: bool = Field(default=False, alias="LOKI_ENABLED")

    jwt_hs256_secret: SecretStr | None = Field(default=None, alias="JWT_HS256_SECRET")

    cost_gpt4o_input_per_1m: float = Field(default=2.5, alias="COST_GPT4O_INPUT_PER_1M")
    cost_gpt4o_output_per_1m: float = Field(default=10.0, alias="COST_GPT4O_OUTPUT_PER_1M")
    cost_embedding_per_1m: float = Field(default=0.13, alias="COST_EMBEDDING_PER_1M")

    marketplace_sync_enabled: bool = Field(default=True, alias="MARKETPLACE_SYNC_ENABLED")
    marketplace_sync_hours: int = Field(default=168, alias="MARKETPLACE_SYNC_HOURS")
    default_tenant_id: str = Field(default="1", alias="DEFAULT_TENANT_ID")


@lru_cache
def get_settings() -> Settings:
    return Settings()
