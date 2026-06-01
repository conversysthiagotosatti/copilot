"""Configuração de LLM do copilot em ParametroCliente (por cliente)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.conf import settings as dj_settings

from cloud_marketplace_copilot.services.llm_model_resolver import (
    SUPPORTED_LLM_PROVIDERS,
    resolve_openai_model_id,
)

PARAM_PROVIDER = "COPILOT_LLM_PROVIDER"
PARAM_MODEL = "COPILOT_LLM_MODEL"
PARAM_VERSION = "COPILOT_LLM_VERSION"
PARAM_OVERRIDE = "COPILOT_LLM_DEFAULT_OVERRIDE"
PARAM_INTENT_USE_DEFAULT = "COPILOT_INTENT_LLM_USE_DEFAULT"

ALL_LLM_PARAM_NAMES: tuple[str, ...] = (
    PARAM_PROVIDER,
    PARAM_MODEL,
    PARAM_VERSION,
    PARAM_OVERRIDE,
    PARAM_INTENT_USE_DEFAULT,
)

_PARAM_DESCRIPTIONS: dict[str, str] = {
    PARAM_PROVIDER: "Provedor LLM do copilot (openai, azure, anthropic, …).",
    PARAM_MODEL: "Família do modelo (ex. gpt-4o-mini, gpt-4o).",
    PARAM_VERSION: "Versão/snapshot opcional (ex. 2024-07-18). Vazio = alias latest.",
    PARAM_OVERRIDE: "Override completo do model ID (opcional). Substitui provider+model+version.",
    PARAM_INTENT_USE_DEFAULT: "true = todos os intents usam o mesmo modelo; false = usa INTENT_MODEL_* do servidor.",
}


@dataclass(frozen=True)
class ClienteLlmConfig:
    cliente_id: int
    provider: str
    model: str
    version: str | None
    default_override: str | None
    intent_use_default: bool
    resolved_model: str
    source: str  # parametro | env


def is_llm_config_param_name(nome: str) -> bool:
    n = (nome or "").strip().upper()
    if not n:
        return False
    return n in ALL_LLM_PARAM_NAMES or n.startswith("COPILOT_LLM_")


def _env_fallback_config(cliente_id: int) -> ClienteLlmConfig:
    legacy = (getattr(dj_settings, "OPENAI_MODEL", None) or "").strip() or None
    provider = getattr(dj_settings, "COPILOT_LLM_PROVIDER", "openai")
    model = getattr(dj_settings, "COPILOT_LLM_MODEL", "gpt-4o-mini")
    version = getattr(dj_settings, "COPILOT_LLM_VERSION", None)
    intent_raw = getattr(dj_settings, "COPILOT_INTENT_LLM_USE_DEFAULT", "true")
    intent_use = str(intent_raw).lower() in ("1", "true", "yes")
    resolved = resolve_openai_model_id(
        provider, model, version, legacy_override=legacy
    )
    return ClienteLlmConfig(
        cliente_id=cliente_id,
        provider=str(provider).strip().lower() or "openai",
        model=str(model).strip() or "gpt-4o-mini",
        version=(str(version).strip() if version else None) or None,
        default_override=legacy,
        intent_use_default=intent_use,
        resolved_model=resolved,
        source="env",
    )


def _get_param_value(cliente_id: int, nome: str) -> str | None:
    from parametro.models import ParametroCliente

    row = (
        ParametroCliente.objects.filter(cliente_id=cliente_id, nome__iexact=nome)
        .order_by("-atualizado_em", "id")
        .first()
    )
    if row is None:
        return None
    v = (row.valor or "").strip()
    return v if v else None


def _has_any_llm_param(cliente_id: int) -> bool:
    for nome in ALL_LLM_PARAM_NAMES:
        if _get_param_value(cliente_id, nome):
            return True
    return False


def load_cliente_llm_config(cliente_id: int) -> ClienteLlmConfig:
    """Lê ParametroCliente; se ausente, usa variáveis de ambiente do servidor."""
    if not _has_any_llm_param(cliente_id):
        return _env_fallback_config(cliente_id)

    provider = _get_param_value(cliente_id, PARAM_PROVIDER) or "openai"
    model = _get_param_value(cliente_id, PARAM_MODEL) or "gpt-4o-mini"
    version = _get_param_value(cliente_id, PARAM_VERSION)
    override = _get_param_value(cliente_id, PARAM_OVERRIDE)
    intent_raw = _get_param_value(cliente_id, PARAM_INTENT_USE_DEFAULT)
    intent_use = True if intent_raw is None else str(intent_raw).lower() in ("1", "true", "yes")

    resolved = resolve_openai_model_id(
        provider, model, version, legacy_override=override
    )
    return ClienteLlmConfig(
        cliente_id=cliente_id,
        provider=provider.lower(),
        model=model,
        version=version or None,
        default_override=override,
        intent_use_default=intent_use,
        resolved_model=resolved,
        source="parametro",
    )


def resolve_cliente_openai_model_id(cliente_id: int) -> str:
    return load_cliente_llm_config(cliente_id).resolved_model


def config_to_api_dict(cfg: ClienteLlmConfig) -> dict[str, Any]:
    return {
        "cliente_id": cfg.cliente_id,
        "provider": cfg.provider,
        "model": cfg.model,
        "version": cfg.version or "",
        "default_override": cfg.default_override or "",
        "intent_use_default": cfg.intent_use_default,
        "resolved_model": cfg.resolved_model,
        "source": cfg.source,
        "supported_providers": sorted(SUPPORTED_LLM_PROVIDERS),
        "param_names": list(ALL_LLM_PARAM_NAMES),
    }


def _fix_parametro_id_sequence() -> None:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT setval(
                pg_get_serial_sequence('parametro_parametrocliente', 'id'),
                COALESCE((SELECT MAX(id) FROM parametro_parametrocliente), 1)
            )
            """
        )


def _upsert_param(
    cliente_id: int,
    nome: str,
    valor: str,
    *,
    descricao: str | None = None,
) -> None:
    from parametro.models import ParametroCliente

    defaults = {
        "valor": valor,
        "descricao": descricao or _PARAM_DESCRIPTIONS.get(nome, ""),
    }
    try:
        ParametroCliente.objects.update_or_create(
            cliente_id=cliente_id,
            nome=nome,
            defaults=defaults,
        )
    except Exception:
        _fix_parametro_id_sequence()
        ParametroCliente.objects.update_or_create(
            cliente_id=cliente_id,
            nome=nome,
            defaults=defaults,
        )


def save_cliente_llm_config(
    cliente_id: int,
    *,
    provider: str,
    model: str,
    version: str | None = None,
    default_override: str | None = None,
    intent_use_default: bool = True,
) -> ClienteLlmConfig:
    """Grava parâmetros canônicos em ParametroCliente."""
    prov = (provider or "openai").strip().lower()
    if prov not in SUPPORTED_LLM_PROVIDERS:
        prov = "openai"
    fam = (model or "gpt-4o-mini").strip()
    ver = (version or "").strip()
    override = (default_override or "").strip()

    _upsert_param(cliente_id, PARAM_PROVIDER, prov)
    _upsert_param(cliente_id, PARAM_MODEL, fam)
    _upsert_param(cliente_id, PARAM_VERSION, ver)
    _upsert_param(cliente_id, PARAM_OVERRIDE, override)
    _upsert_param(
        cliente_id,
        PARAM_INTENT_USE_DEFAULT,
        "true" if intent_use_default else "false",
    )

    return load_cliente_llm_config(cliente_id)
