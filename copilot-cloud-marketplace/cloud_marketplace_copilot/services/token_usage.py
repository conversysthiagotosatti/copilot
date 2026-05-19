"""Normalizacao de uso de tokens para persistencia."""

from __future__ import annotations


def rough_token_estimate(text: str) -> int:
    """Estimativa grosseja (~4 chars/token) para mensagem do usuario."""
    if not text:
        return 0
    return max(1, (len(text) + 20) // 4)


def coerce_positive_int(value: object | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def normalize_llm_usage(
    prompt_tokens: object | None,
    completion_tokens: object | None,
    total_tokens: object | None,
) -> tuple[int | None, int | None, int | None]:
    pt = coerce_positive_int(prompt_tokens)
    ct = coerce_positive_int(completion_tokens)
    tt = coerce_positive_int(total_tokens)
    if tt is None and pt is not None and ct is not None:
        tt = pt + ct
    return pt, ct, tt
