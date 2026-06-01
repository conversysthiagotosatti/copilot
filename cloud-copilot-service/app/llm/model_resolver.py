"""Resolve provedor + família de modelo + versão (snapshot) para ID LiteLLM/OpenAI."""

from __future__ import annotations

import re

# Provedores aceitos em COPILOT_LLM_PROVIDER (LiteLLM prefix quando != openai)
SUPPORTED_LLM_PROVIDERS: frozenset[str] = frozenset(
    {
        "openai",
        "azure",
        "anthropic",
        "gemini",
        "google",
        "groq",
        "ollama",
        "bedrock",
        "cohere",
    }
)

# Famílias comuns (documentação / validação leve)
COMMON_LLM_FAMILIES: frozenset[str] = frozenset(
    {
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4.1",
        "gpt-4.1-mini",
        "gpt-4-turbo",
        "gpt-3.5-turbo",
        "o1",
        "o1-mini",
        "o3-mini",
        "claude-3-5-sonnet",
        "claude-3-5-haiku",
        "claude-3-opus",
        "gemini-2.0-flash",
        "gemini-1.5-pro",
        "gemini-1.5-flash",
    }
)

_VERSION_RE = re.compile(r"-\d{4}-\d{2}-\d{2}$")


def normalize_provider(provider: str | None) -> str:
    p = (provider or "openai").strip().lower()
    if p == "litellm":
        return "openai"
    return p if p in SUPPORTED_LLM_PROVIDERS else "openai"


def compose_model_with_version(model: str, version: str | None = None) -> str:
    """Junta família + snapshot (ex. gpt-4o-mini + 2024-07-18)."""
    model = (model or "").strip()
    if not model:
        return "gpt-4o-mini"
    version = (version or "").strip()
    if not version:
        return model
    if version in model or _VERSION_RE.search(model):
        return model
    return f"{model}-{version}"


def resolve_litellm_model(
    provider: str | None,
    model: str | None,
    version: str | None = None,
) -> str:
    """
    Monta o identificador usado em litellm.acompletion(model=...).

    - openai: ``gpt-4o-mini-2024-07-18``
    - azure: ``azure/gpt-4o`` (deployment no campo model)
    - anthropic: ``anthropic/claude-3-5-sonnet-20241022``
    """
    raw = (model or "").strip()
    if not raw:
        raw = "gpt-4o-mini"
    # ID completo (override manual, fine-tune, proxy)
    if "/" in raw or raw.startswith("ft:"):
        return raw
    prov = normalize_provider(provider)
    composed = compose_model_with_version(raw, version)
    if prov == "openai":
        return composed
    return f"{prov}/{composed}"


def is_full_model_id(value: str | None) -> bool:
    v = (value or "").strip()
    return bool(v) and ("/" in v or v.startswith("ft:"))


def resolve_role_model(
    *,
    provider: str | None,
    model: str | None,
    version: str | None = None,
    default_provider: str | None = None,
    default_version: str | None = None,
) -> str:
    """Resolve modelo de um papel (rag, reasoning, …) herdando provider/versão padrão."""
    raw = (model or "").strip()
    if not raw:
        return resolve_litellm_model(
            default_provider,
            "gpt-4o-mini",
            default_version,
        )
    if is_full_model_id(raw):
        return raw
    prov = normalize_provider(provider or default_provider)
    ver = version if version is not None else default_version
    return resolve_litellm_model(prov, raw, ver)
