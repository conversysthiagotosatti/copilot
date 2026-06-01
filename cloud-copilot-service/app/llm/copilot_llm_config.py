"""Configuração efetiva de LLM do copilot (a partir de Settings / env)."""

from __future__ import annotations

from dataclasses import dataclass
from app.intent.schemas import EnterpriseIntent
from app.services.cliente_llm_config import ClienteLlmOverrides
from app.llm.model_resolver import (
    COMMON_LLM_FAMILIES,
    SUPPORTED_LLM_PROVIDERS,
    is_full_model_id,
    normalize_provider,
    resolve_litellm_model,
    resolve_role_model,
)

from app.config.settings import Settings


@dataclass(frozen=True)
class CopilotLlmConfigSnapshot:
    provider: str
    model: str
    version: str | None
    resolved_model: str
    default_override: str | None
    intent_use_default: bool
    intent_models: dict[str, str]


def get_resolved_default_llm(
    settings: Settings,
    cliente: ClienteLlmOverrides | None = None,
) -> str:
    if cliente and cliente.resolved_model:
        if cliente.default_override:
            return cliente.default_override
        return cliente.resolved_model
    override = (settings.default_llm_model or "").strip()
    if override:
        return override
    return resolve_litellm_model(
        settings.copilot_llm_provider,
        settings.copilot_llm_model,
        settings.copilot_llm_version,
    )


def _effective_provider(settings: Settings, cliente: ClienteLlmOverrides | None) -> str:
    if cliente and cliente.source == "parametro":
        return cliente.provider
    return settings.copilot_llm_provider


def _effective_version(settings: Settings, cliente: ClienteLlmOverrides | None) -> str | None:
    if cliente and cliente.source == "parametro":
        return cliente.version
    return settings.copilot_llm_version


def _intent_use_default(settings: Settings, cliente: ClienteLlmOverrides | None) -> bool:
    if cliente and cliente.source == "parametro":
        return cliente.intent_use_default
    return settings.intent_llm_use_copilot_default


def get_resolved_vision_llm(
    settings: Settings,
    cliente: ClienteLlmOverrides | None = None,
) -> str:
    if settings.chat_image_vision_use_copilot_llm:
        return get_resolved_default_llm(settings, cliente)
    raw = (settings.chat_image_vision_model or "").strip()
    if is_full_model_id(raw):
        return raw
    prov = _effective_provider(settings, cliente)
    ver = _effective_version(settings, cliente)
    fam = (cliente.model if cliente and cliente.source == "parametro" else None) or settings.copilot_llm_model
    return resolve_role_model(
        provider=prov,
        model=raw or fam,
        version=ver,
        default_provider=prov,
        default_version=ver,
    )


def _resolve_intent_family(
    settings: Settings,
    family: str,
    cliente: ClienteLlmOverrides | None = None,
) -> str:
    if _intent_use_default(settings, cliente):
        return get_resolved_default_llm(settings, cliente)
    prov = _effective_provider(settings, cliente)
    ver = _effective_version(settings, cliente)
    return resolve_role_model(
        provider=prov,
        model=family,
        version=ver,
        default_provider=prov,
        default_version=ver,
    )


def resolve_intent_model(
    settings: Settings,
    intent: EnterpriseIntent,
    cliente: ClienteLlmOverrides | None = None,
) -> str:
    mapping: dict[EnterpriseIntent, str] = {
        EnterpriseIntent.small_talk: settings.intent_model_small_talk,
        EnterpriseIntent.general_knowledge: settings.intent_model_general,
        EnterpriseIntent.rag_required: settings.intent_model_rag,
        EnterpriseIntent.tool_execution: settings.intent_model_tools,
        EnterpriseIntent.workflow: settings.intent_model_workflow,
        EnterpriseIntent.reasoning: settings.intent_model_reasoning,
        EnterpriseIntent.security_suspicious: settings.intent_model_security,
    }
    family = mapping.get(intent, settings.copilot_llm_model)
    return _resolve_intent_family(settings, family, cliente)


def build_llm_config_snapshot(
    settings: Settings,
    cliente: ClienteLlmOverrides | None = None,
) -> CopilotLlmConfigSnapshot:
    override = (
        (cliente.default_override if cliente and cliente.source == "parametro" else None)
        or (settings.default_llm_model or "").strip()
        or None
    )
    intent_models = {
        "small_talk": _resolve_intent_family(settings, settings.intent_model_small_talk, cliente),
        "general": _resolve_intent_family(settings, settings.intent_model_general, cliente),
        "rag": _resolve_intent_family(settings, settings.intent_model_rag, cliente),
        "tools": _resolve_intent_family(settings, settings.intent_model_tools, cliente),
        "workflow": _resolve_intent_family(settings, settings.intent_model_workflow, cliente),
        "reasoning": _resolve_intent_family(settings, settings.intent_model_reasoning, cliente),
        "security": _resolve_intent_family(settings, settings.intent_model_security, cliente),
    }
    prov = _effective_provider(settings, cliente)
    model = (
        (cliente.model if cliente and cliente.source == "parametro" else None)
        or settings.copilot_llm_model
        or "gpt-4o-mini"
    ).strip()
    ver = _effective_version(settings, cliente)
    return CopilotLlmConfigSnapshot(
        provider=normalize_provider(prov),
        model=model,
        version=(ver or "").strip() or None,
        resolved_model=get_resolved_default_llm(settings, cliente),
        default_override=override,
        intent_use_default=_intent_use_default(settings, cliente),
        intent_models=intent_models,
    )


def supported_providers_list() -> list[str]:
    return sorted(SUPPORTED_LLM_PROVIDERS)


def supported_families_list() -> list[str]:
    return sorted(COMMON_LLM_FAMILIES)
