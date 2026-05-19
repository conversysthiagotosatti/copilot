"""FinOps billing API wrapper."""

from __future__ import annotations

from typing import Any

import httpx

from app.config.settings import get_settings
from app.tools.base import BaseTool, ToolContext


class BillingApiTool(BaseTool):
    def __init__(self, base_url: str | None = None) -> None:
        super().__init__("billing_api")
        self.base_url = base_url

    async def invoke(self, payload: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        settings = get_settings()
        base = self.base_url or getattr(settings, "billing_api_base_url", "") or ""
        period = payload.get("period", "month")
        if not base:
            return {
                "ok": True,
                "tenant_id": str(ctx.tenant_id),
                "period": period,
                "costs": [],
                "message": "Billing API not configured",
            }
        headers: dict[str, str] = {"Accept": "application/json"}
        token = payload.get("bearer_token")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        params: dict[str, Any] = {"tenant_id": str(ctx.tenant_id), "period": period}
        if payload.get("resource_type"):
            params["resource_type"] = payload["resource_type"]
        async with httpx.AsyncClient(timeout=ctx.timeout_seconds) as client:
            r = await client.get(f"{base.rstrip('/')}/costs", headers=headers, params=params)
        return {
            "ok": r.is_success,
            "status_code": r.status_code,
            "body": r.json() if r.is_success else r.text[:2000],
        }
