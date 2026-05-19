"""Minimal prompt assembly — reduce duplication and token waste."""

from __future__ import annotations

from app.prompts.optimizer import compress_whitespace, deduplicate_sections, estimate_tokens, truncate_to_token_budget


def minimize_system_prompt(full_system: str, *, max_chars: int = 1200) -> str:
    """Keep only first operational block; drop repeated boilerplate lines."""
    text = compress_whitespace(full_system)
    if len(text) <= max_chars:
        return text
    parts = [p.strip() for p in text.split("\n\n") if p.strip()]
    parts = deduplicate_sections(parts)
    out: list[str] = []
    used = 0
    for p in parts:
        if used + len(p) > max_chars:
            break
        out.append(p)
        used += len(p) + 2
    return "\n\n".join(out) if out else text[:max_chars]


def build_minimal_composed_prompt(
    *,
    system: str,
    tenant: str | None,
    rag: str | None,
    runtime: str | None,
    user: str,
    max_total_tokens: int,
) -> tuple[str, dict[str, int]]:
    """Layered minimal prompt: SYSTEM, TENANT, RAG, RUNTIME, USER."""
    layers: list[str] = []
    if system:
        layers.append(f"<SYSTEM>\n{minimize_system_prompt(system)}\n</SYSTEM>")
    if tenant:
        t = compress_whitespace(tenant)
        if t:
            layers.append(f"<TENANT>\n{t[:800]}\n</TENANT>")
    if rag:
        r = compress_whitespace(rag)
        if r:
            layers.append(f"<RAG>\n{r}\n</RAG>")
    if runtime:
        rt = compress_whitespace(runtime)
        if rt:
            layers.append(f"<RUNTIME>\n{rt[:400]}\n</RUNTIME>")
    layers.append(f"<USER>\n{compress_whitespace(user)}\n</USER>")

    from app.telemetry.metrics import metrics_registry

    composed = "\n\n".join(deduplicate_sections(layers))
    tokens_before = estimate_tokens(composed)
    if tokens_before > max_total_tokens:
        metrics_registry.prompt_overflow_events.inc()
    composed = truncate_to_token_budget(composed, max_total_tokens)
    tokens_after = estimate_tokens(composed)
    return composed, {
        "tokens_before": tokens_before,
        "tokens_after": tokens_after,
        "reduction": max(0, tokens_before - tokens_after),
    }
