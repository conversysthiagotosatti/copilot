"""Observability agent — telemetry, traces, cost hints."""

from __future__ import annotations

import time

import httpx

from app.config.settings import get_settings
from app.runtime.state import AgentRuntimeState


class ObservabilityRuntimeAgent:
    name = "observability"

    async def run(self, state: AgentRuntimeState) -> dict:
        settings = get_settings()
        started = (state.get("telemetry") or {}).get("started_at")
        duration_ms = int((time.perf_counter() - started) * 1000) if started else 0

        payload = {
            "tenant_id": state["tenant_id"],
            "trace_id": state.get("trace_id"),
            "workflow_id": state.get("workflow_id"),
            "event": "workflow.completed",
            "duration_ms": duration_ms,
            "status": state.get("status"),
            "risk_level": state.get("risk_level"),
            "retry_count": state.get("retry_count", 0),
        }

        if settings.observability_enabled:
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    await client.post(
                        f"{settings.observability_base_url.rstrip('/')}/api/v1/telemetry/workflows",
                        json={
                            "tenant_id": state["tenant_id"],
                            "trace_id": state.get("trace_id"),
                            "workflow_id": state.get("workflow_id") or "unknown",
                            "duration_ms": float(payload.get("duration_ms", 0)),
                            "success": payload.get("status") == "completed",
                            "retries": int(state.get("retry_count", 0)),
                        },
                    )
            except Exception:
                pass

        return payload
