"""Telemetria de agentes para o AI Observability (:8030)."""

from __future__ import annotations

import logging
import uuid
from typing import Any

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)


def _enabled() -> bool:
    return getattr(settings, "OBSERVABILITY_ENABLED", True)


def _base_url() -> str:
    return (getattr(settings, "OBSERVABILITY_BASE_URL", None) or "http://127.0.0.1:8030").rstrip(
        "/"
    )


def report_credit_agent_execution(
    *,
    cliente_id: int,
    session_id: int | None = None,
    external_session_id: str | None = None,
    action: str,
    latency_ms: int | float,
    success: bool = True,
    outcome: str | None = None,
    amount: float | None = None,
    reply: str | None = None,
    error: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    if not _enabled():
        return
    tenant_id = str(int(cliente_id))
    trace_id = f"credit-{session_id or 'na'}-{uuid.uuid4().hex[:8]}"
    body: dict[str, Any] = {
        "tenant_id": tenant_id,
        "trace_id": trace_id,
        "agent": "credit_agent",
        "action": action,
        "latency_ms": float(latency_ms),
        "success": success,
        "outcome": outcome or ("success" if success else "failed"),
        "service": "copilot-marketplace",
        "session_id": str(external_session_id or session_id or ""),
        "cliente_id": int(cliente_id),
        "amount": amount,
        "reply_preview": (reply or "")[:500] if reply else None,
        "error": (error or "")[:500] if error else None,
        "metadata": metadata or {},
    }
    headers = {
        "X-Tenant-ID": tenant_id,
        "X-Trace-ID": trace_id,
        "Content-Type": "application/json",
    }
    if body.get("session_id"):
        headers["X-Session-ID"] = str(body["session_id"])
    try:
        with httpx.Client(timeout=5.0) as client:
            client.post(f"{_base_url()}/api/v1/telemetry/agents", json=body, headers=headers)
    except Exception as exc:
        logger.warning("observability_agent_report_failed agent=credit_agent error=%s", exc)
