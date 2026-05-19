"""Tenant-aware configuration: feature flags, quotas, cloud/AI policies."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.config.logging import get_logger
from app.rag.collections import rag_collection_name

logger = get_logger(__name__)

DEFAULT_SETTINGS: dict[str, Any] = {
    "cloud": {
        "providers": ["vmware", "proxmox", "kubernetes", "greenlake"],
        "allowed_vm_sizes": ["small", "medium", "large"],
        "default_region": "sa-east-1",
    },
    "ai": {
        "enabled": True,
        "allowed_models": ["gpt-4o", "gpt-4o-mini", "llama3"],
        "rag_enabled": True,
        "max_tokens_month": 500_000,
    },
    "security": {
        "mfa_required": False,
        "session_timeout_minutes": 30,
    },
}


class CloudPolicy(BaseModel):
    providers: list[str] = Field(default_factory=lambda: list(DEFAULT_SETTINGS["cloud"]["providers"]))
    allowed_vm_sizes: list[str] = Field(default_factory=lambda: list(DEFAULT_SETTINGS["cloud"]["allowed_vm_sizes"]))
    default_region: str = "sa-east-1"


class AiPolicy(BaseModel):
    enabled: bool = True
    allowed_models: list[str] = Field(default_factory=lambda: list(DEFAULT_SETTINGS["ai"]["allowed_models"]))
    rag_enabled: bool = True
    max_tokens_month: int = 500_000


class SecurityPolicy(BaseModel):
    mfa_required: bool = False
    session_timeout_minutes: int = 30


class TenantSettings(BaseModel):
    cloud: CloudPolicy = Field(default_factory=CloudPolicy)
    ai: AiPolicy = Field(default_factory=AiPolicy)
    security: SecurityPolicy = Field(default_factory=SecurityPolicy)
    branding: dict[str, Any] = Field(default_factory=dict)
    feature_flags: dict[str, bool] = Field(default_factory=dict)


class TenantConfigEngine:
    """Resolves effective tenant policy (in-memory defaults; wire to Postgres repo in production)."""

    _cache: dict[UUID, TenantSettings] = {}

    def get(self, tenant_id: UUID, raw: dict[str, Any] | None = None) -> TenantSettings:
        merged = {**DEFAULT_SETTINGS, **(raw or {})}
        try:
            return TenantSettings.model_validate(merged)
        except Exception:
            logger.warning("tenant_settings_invalid", tenant_id=str(tenant_id))
            return TenantSettings()

    def assert_model_allowed(self, tenant_id: UUID, model: str, settings: TenantSettings | None = None) -> None:
        s = settings or self.get(tenant_id)
        if not s.ai.enabled:
            raise PermissionError("AI desabilitado para este tenant.")
        allowed = {m.lower() for m in s.ai.allowed_models}
        if model.lower() not in allowed and "*" not in allowed:
            raise PermissionError(f"Modelo '{model}' nao permitido para o tenant.")

    def assert_provider_allowed(self, tenant_id: UUID, provider: str, settings: TenantSettings | None = None) -> None:
        s = settings or self.get(tenant_id)
        providers = {p.lower() for p in s.cloud.providers}
        if provider.lower() not in providers:
            raise PermissionError(f"Provider '{provider}' nao permitido.")

    def rag_collection(self, tenant_id: UUID) -> str:
        return rag_collection_name(tenant_id)

    def to_api_dict(self, tenant_id: UUID, display_name: str | None, raw: dict[str, Any]) -> dict[str, Any]:
        s = self.get(tenant_id, raw)
        return {
            "tenant_id": str(tenant_id),
            "display_name": display_name,
            "settings": s.model_dump(),
            "rag_collection": self.rag_collection(tenant_id),
        }
