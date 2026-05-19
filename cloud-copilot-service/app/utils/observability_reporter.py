"""Envia telemetria de chat para o AI Observability (:8030)."""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.schemas.chat import ChatRequest

logger = get_logger(__name__)


def _observability_tenant_id(req: ChatRequest, settings: Settings) -> str:
    raw = req.metadata.get("cliente_id")
    if raw is not None:
        try:
            return str(int(raw))
        except (TypeError, ValueError):
            pass
    default = getattr(settings, "default_cliente_id", None)
    if default is not None:
        return str(int(default))
    return str(req.tenant_id)


async def report_chat_to_observability(
    req: ChatRequest,
    *,
    model: str | None,
    latency_ms: int,
    rag_latency_ms: int | None = None,
    llm_latency_ms: int | None = None,
    input_tokens: int | None,
    output_tokens: int | None,
    outcome: str,
    reply: str,
    gated_reason: str | None,
    citations: list[str],
    settings: Settings | None = None,
) -> None:
    s = settings or get_settings()
    if not getattr(s, "observability_enabled", True):
        return
    base = (getattr(s, "observability_base_url", None) or "http://127.0.0.1:8030").rstrip("/")
    tenant_id = _observability_tenant_id(req, s)
    trace_id = f"copilot-{req.session_id}-{uuid.uuid4().hex[:8]}"
    rag_ms = float(rag_latency_ms) if rag_latency_ms is not None else None
    llm_ms = float(llm_latency_ms) if llm_latency_ms is not None else None
    if llm_ms is None and rag_ms is not None:
        llm_ms = max(0.0, float(latency_ms) - rag_ms)
    body: dict[str, Any] = {
        "tenant_id": tenant_id,
        "trace_id": trace_id,
        "model": model or "unknown",
        "latency_ms": float(latency_ms),
        "rag_latency_ms": rag_ms,
        "llm_latency_ms": llm_ms,
        "input_tokens": int(input_tokens or 0),
        "output_tokens": int(output_tokens or 0),
        "outcome": outcome,
        "session_id": str(req.session_id),
        "reply_preview": (reply or "")[:500],
        "rag_chunks_used": len(citations),
        "gated_reason": gated_reason,
        "citations": citations[:16],
    }
    headers = {
        "X-Tenant-ID": tenant_id,
        "X-Trace-ID": trace_id,
        "X-Session-ID": str(req.session_id),
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(f"{base}/api/v1/telemetry/llm", json=body, headers=headers)
    except Exception as exc:
        logger.warning("observability_report_failed", error=str(exc))
