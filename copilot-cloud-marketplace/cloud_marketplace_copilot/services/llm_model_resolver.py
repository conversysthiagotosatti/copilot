"""Resolve provedor + modelo + versão para chamadas OpenAI no marketplace."""

from __future__ import annotations

import re

SUPPORTED_LLM_PROVIDERS = frozenset(
    {"openai", "azure", "anthropic", "gemini", "google", "groq", "ollama", "bedrock", "cohere"}
)
_VERSION_RE = re.compile(r"-\d{4}-\d{2}-\d{2}$")


def normalize_provider(provider: str | None) -> str:
    p = (provider or "openai").strip().lower()
    return p if p in SUPPORTED_LLM_PROVIDERS else "openai"


def compose_model_with_version(model: str, version: str | None = None) -> str:
    model = (model or "").strip() or "gpt-4o-mini"
    version = (version or "").strip()
    if not version or version in model or _VERSION_RE.search(model):
        return model
    return f"{model}-{version}"


def resolve_openai_model_id(
    provider: str | None,
    model: str | None,
    version: str | None = None,
    *,
    legacy_override: str | None = None,
) -> str:
    """
    ID enviado em ``model`` na API OpenAI Chat Completions.

    Marketplace usa API OpenAI direta; para ``azure``/outros prefira o FastAPI (8020).
    """
    override = (legacy_override or "").strip()
    if override:
        return override
    raw = (model or "").strip() or "gpt-4o-mini"
    if "/" in raw or raw.startswith("ft:"):
        return raw.split("/")[-1] if "/" in raw else raw
    prov = normalize_provider(provider)
    composed = compose_model_with_version(raw, version)
    if prov != "openai":
        return composed
    return composed


def get_copilot_llm_from_django_settings() -> str:
    from django.conf import settings as dj

    legacy = (getattr(dj, "OPENAI_MODEL", None) or "").strip() or None
    return resolve_openai_model_id(
        getattr(dj, "COPILOT_LLM_PROVIDER", "openai"),
        getattr(dj, "COPILOT_LLM_MODEL", "gpt-4o-mini"),
        getattr(dj, "COPILOT_LLM_VERSION", None),
        legacy_override=legacy,
    )
