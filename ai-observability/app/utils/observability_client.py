"""HTTP client for copilot services to emit telemetry."""

from __future__ import annotations

from typing import Any

import httpx

from app.config.settings import get_settings


class ObservabilityClient:
    def __init__(self, base_url: str | None = None, timeout: float = 5.0) -> None:
        self.base_url = (base_url or "http://127.0.0.1:8030").rstrip("/")
        self.timeout = timeout

    def _headers(self, tenant_id: str, trace_id: str, **extra: str | None) -> dict[str, str]:
        h = {"X-Tenant-ID": tenant_id, "X-Trace-ID": trace_id, "Content-Type": "application/json"}
        if extra.get("user_id"):
            h["X-User-ID"] = str(extra["user_id"])
        if extra.get("workflow_id"):
            h["X-Workflow-ID"] = str(extra["workflow_id"])
        if extra.get("session_id"):
            h["X-Session-ID"] = str(extra["session_id"])
        return h

    async def report_llm(
        self,
        *,
        tenant_id: str,
        trace_id: str,
        model: str,
        latency_ms: float,
        input_tokens: int,
        output_tokens: int,
        outcome: str = "success",
        workflow_id: str | None = None,
        session_id: str | None = None,
        user_id: str | None = None,
        reply_preview: str | None = None,
        rag_chunks_used: int = 0,
        avg_similarity: float = 0.0,
        gated_reason: str | None = None,
        citations: list[str] | None = None,
    ) -> dict[str, Any]:
        body = {
            "tenant_id": tenant_id,
            "trace_id": trace_id,
            "model": model,
            "latency_ms": latency_ms,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "outcome": outcome,
            "workflow_id": workflow_id,
            "session_id": session_id,
            "user_id": user_id,
            "reply_preview": (reply_preview or "")[:2000],
            "rag_chunks_used": rag_chunks_used,
            "avg_similarity": avg_similarity,
            "gated_reason": gated_reason,
            "citations": citations or [],
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(
                f"{self.base_url}/api/v1/telemetry/llm",
                json=body,
                headers=self._headers(tenant_id, trace_id, user_id=user_id, workflow_id=workflow_id, session_id=session_id),
            )
            r.raise_for_status()
            return r.json()

    async def report_rag(
        self,
        *,
        tenant_id: str,
        trace_id: str,
        collection: str,
        latency_ms: float,
        similarity_scores: list[float],
        workflow_id: str | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        body = {
            "tenant_id": tenant_id,
            "trace_id": trace_id,
            "collection": collection,
            "latency_ms": latency_ms,
            "similarity_scores": similarity_scores,
            "workflow_id": workflow_id,
            "session_id": session_id,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(
                f"{self.base_url}/api/v1/telemetry/rag",
                json=body,
                headers=self._headers(tenant_id, trace_id, workflow_id=workflow_id, session_id=session_id),
            )
            r.raise_for_status()
            return r.json()
