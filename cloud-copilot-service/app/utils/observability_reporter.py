"""Envia telemetria de chat para o AI Observability (:8030)."""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.schemas.chat import ChatRequest

logger = get_logger(__name__)


def resolve_observability_tenant_id(
    *,
    tenant_id: str | None = None,
    metadata: dict | None = None,
    settings: Settings | None = None,
) -> str:
    """ID de tenant usado no AI Observability (normalmente cliente_id numérico)."""
    s = settings or get_settings()
    meta = metadata or {}
    raw = meta.get("cliente_id")
    if raw is not None:
        try:
            return str(int(raw))
        except (TypeError, ValueError):
            pass
    default = getattr(s, "default_cliente_id", None)
    if default is not None:
        return str(int(default))
    if tenant_id:
        try:
            return str(int(tenant_id))
        except (TypeError, ValueError):
            return str(tenant_id)
    return "1"


def _observability_tenant_id(req: ChatRequest, settings: Settings) -> str:
    return resolve_observability_tenant_id(
        tenant_id=str(req.tenant_id),
        metadata=req.metadata,
        settings=settings,
    )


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


async def report_agent_execution(
    *,
    tenant_id: str,
    trace_id: str,
    agent: str,
    action: str = "run",
    latency_ms: int | float,
    success: bool = True,
    outcome: str | None = None,
    service: str = "cloud-copilot",
    workflow_id: str | None = None,
    session_id: str | None = None,
    user_id: str | None = None,
    amount: float | None = None,
    cliente_id: int | None = None,
    reply_preview: str | None = None,
    error: str | None = None,
    metadata: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> None:
    """Reporta execução de agente (credit_agent, nós LangGraph, etc.) ao AI Observability."""
    s = settings or get_settings()
    if not getattr(s, "observability_enabled", True):
        return
    base = (getattr(s, "observability_base_url", None) or "http://127.0.0.1:8030").rstrip("/")
    tid = str(tenant_id)
    body: dict[str, Any] = {
        "tenant_id": tid,
        "trace_id": trace_id or f"agent-{uuid.uuid4().hex[:12]}",
        "agent": agent,
        "action": action,
        "latency_ms": float(latency_ms),
        "success": success,
        "outcome": outcome,
        "service": service,
        "workflow_id": workflow_id,
        "session_id": session_id,
        "user_id": user_id,
        "amount": amount,
        "cliente_id": cliente_id,
        "reply_preview": (reply_preview or "")[:500] if reply_preview else None,
        "error": (error or "")[:500] if error else None,
        "metadata": metadata or {},
    }
    headers = {
        "X-Tenant-ID": tid,
        "X-Trace-ID": body["trace_id"],
        "Content-Type": "application/json",
    }
    if session_id:
        headers["X-Session-ID"] = str(session_id)
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(f"{base}/api/v1/telemetry/agents", json=body, headers=headers)
    except Exception as exc:
        logger.warning("observability_agent_report_failed", agent=agent, error=str(exc))
