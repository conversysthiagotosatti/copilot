"""HPE GreenLake integrations (stub)."""

from typing import Any

import httpx

from app.tools.base import BaseTool, ToolContext


class GreenLakeTool(BaseTool):
    def __init__(self, api_base: str | None = None) -> None:
        super().__init__("greenlake")
        self.api_base = api_base

    async def invoke(self, payload: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        if not self.api_base:
            return {"ok": False, "message": "GreenLake api_base não configurado.", "tenant_id": str(ctx.tenant_id)}
        async with httpx.AsyncClient(timeout=ctx.timeout_seconds) as client:
            r = await client.post(f"{self.api_base.rstrip('/')}/v1/actions", json=payload)
            return {"ok": r.is_success, "status_code": r.status_code, "body": r.text[:4000]}
