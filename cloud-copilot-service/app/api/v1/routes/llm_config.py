"""Consulta da configuração de LLM do copilot (env / Settings)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.config.settings import Settings, get_settings
from app.llm.copilot_llm_config import (
    build_llm_config_snapshot,
    get_resolved_default_llm,
    get_resolved_vision_llm,
    supported_families_list,
    supported_providers_list,
)
from app.security.rbac import Permission, require_permissions
from app.utils.context import TenantContext

router = APIRouter(prefix="/config", tags=["config"])


@router.get("/llm")
async def get_copilot_llm_config(
    cliente_id: int | None = None,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_read)),
    settings: Settings = Depends(get_settings),
) -> dict:
    cliente_llm = None
    if cliente_id is not None:
        from app.services.cliente_llm_config import fetch_cliente_llm_config_from_marketplace

        cliente_llm = await fetch_cliente_llm_config_from_marketplace(
            cliente_id, settings=settings
        )
    snap = build_llm_config_snapshot(settings, cliente_llm)
    payload = {
        "provider": snap.provider,
        "model": snap.model,
        "version": snap.version,
        "resolved_default_model": snap.resolved_model,
        "default_llm_model_override": snap.default_override,
        "intent_llm_use_copilot_default": snap.intent_use_default,
        "intent_models_resolved": snap.intent_models,
        "vision_model_resolved": get_resolved_vision_llm(settings, cliente_llm),
        "litellm_base_url": settings.litellm_base_url,
        "supported_providers": supported_providers_list(),
        "common_model_families": supported_families_list(),
    }
    if cliente_id is not None:
        payload["cliente_id"] = cliente_id
        payload["cliente_config_source"] = (
            cliente_llm.source if cliente_llm else "env"
        )
    return payload
