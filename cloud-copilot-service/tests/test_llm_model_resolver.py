"""Testes do resolvedor de modelo LLM."""

from app.llm.model_resolver import compose_model_with_version, resolve_litellm_model


def test_compose_model_with_version():
    assert compose_model_with_version("gpt-4o-mini", "2024-07-18") == "gpt-4o-mini-2024-07-18"
    assert compose_model_with_version("gpt-4o-mini-2024-07-18", "2024-07-18") == "gpt-4o-mini-2024-07-18"
    assert compose_model_with_version("gpt-4o-mini", None) == "gpt-4o-mini"


def test_resolve_openai():
    assert resolve_litellm_model("openai", "gpt-4o-mini", "2024-07-18") == "gpt-4o-mini-2024-07-18"
    assert resolve_litellm_model("openai", "gpt-4o", None) == "gpt-4o"


def test_resolve_azure_prefix():
    assert resolve_litellm_model("azure", "gpt-4o", "2024-08-06") == "azure/gpt-4o-2024-08-06"


def test_full_id_passthrough():
    assert resolve_litellm_model("openai", "azure/my-deploy", None) == "azure/my-deploy"
    assert resolve_litellm_model("openai", "ft:gpt-4o-mini:org:abc", None) == "ft:gpt-4o-mini:org:abc"
