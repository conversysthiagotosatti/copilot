"""VMware management tool (stub — wire to VCenter API / PowerCLI bridge)."""

from typing import Any

import httpx

from app.tools.base import BaseTool, ToolContext


class VMwareTool(BaseTool):
    def __init__(self, base_url: str | None = None) -> None:
        super().__init__("vmware")
        self.base_url = base_url

    async def invoke(self, payload: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        if not self.base_url:
            return {"ok": False, "message": "VMware base_url não configurado.", "tenant_id": str(ctx.tenant_id)}
        async with httpx.AsyncClient(timeout=ctx.timeout_seconds) as client:
            r = await client.post(f"{self.base_url.rstrip('/')}/execute", json=payload)
            return {"ok": r.is_success, "status_code": r.status_code, "body": r.text[:4000]}
