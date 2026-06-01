"""Resolucao da chave OpenAI por cliente (ParametroCliente) com fallback para settings."""

from __future__ import annotations

from django.conf import settings
from django.db.models import Q


def openai_api_key_parametro_nomes() -> tuple[str, ...]:
    raw = getattr(
        settings,
        "OPENAI_API_KEY_PARAM_NAMES",
        "OPENAI_API_KEY,openai_api_key,OpenAI API Key",
    )
    if isinstance(raw, (list, tuple)):
        return tuple(str(x).strip() for x in raw if str(x).strip())
    return tuple(
        part.strip()
        for part in str(raw).replace(";", ",").split(",")
        if part.strip()
    )


def _nome_eh_chave_openai(nome: str) -> bool:
    n = (nome or "").strip()
    if not n:
        return False
    lower = n.lower()
    for candidate in openai_api_key_parametro_nomes():
        if lower == candidate.lower():
            return True
    if "openai" in lower and "key" in lower:
        return True
    # Ex.: OPEN_API_KEY (ParametroCliente legado)
    return "open" in lower and "api" in lower and "key" in lower


def mask_parametro_valor_for_llm_context(nome: str, valor: str | None) -> str | None:
    if _nome_eh_chave_openai(nome) and (valor or "").strip():
        return "[redacted]"
    from cloud_marketplace_copilot.services.system_prompt import is_system_prompt_param_name

    if is_system_prompt_param_name(nome) and (valor or "").strip():
        return "[system prompt — usado na camada SYSTEM do LLM]"
    from cloud_marketplace_copilot.services.copilot_llm_parametro import is_llm_config_param_name

    if is_llm_config_param_name(nome) and (valor or "").strip():
        return "[config LLM copilot]"
    return valor


def resolve_openai_api_key(cliente_id: int) -> str:
    """Chave em ParametroCliente (por nome configuravel), depois heuristica openai+key, senao env."""
    from parametro.models import ParametroCliente

    for candidate in openai_api_key_parametro_nomes():
        row = (
            ParametroCliente.objects.filter(cliente_id=cliente_id, nome__iexact=candidate)
            .order_by("id")
            .first()
        )
        if row is not None:
            v = (row.valor or "").strip()
            if v:
                return v

    row = (
        ParametroCliente.objects.filter(cliente_id=cliente_id)
        .filter(Q(nome__icontains="openai") & Q(nome__icontains="key"))
        .order_by("id")
        .first()
    )
    if row is not None:
        v = (row.valor or "").strip()
        if v:
            return v

    return (settings.OPENAI_API_KEY or "").strip()


def first_cliente_id_with_openai_key() -> int | None:
    """Primeiro cliente com chave OpenAI em ParametroCliente (textos globais no RAG)."""
    from parametro.models import ParametroCliente

    for candidate in openai_api_key_parametro_nomes():
        row = (
            ParametroCliente.objects.filter(nome__iexact=candidate)
            .exclude(valor="")
            .order_by("cliente_id")
            .first()
        )
        if row is not None:
            return int(row.cliente_id)

    row = (
        ParametroCliente.objects.filter(Q(nome__icontains="openai") & Q(nome__icontains="key"))
        .exclude(valor="")
        .order_by("cliente_id")
        .first()
    )
    return int(row.cliente_id) if row is not None else None
