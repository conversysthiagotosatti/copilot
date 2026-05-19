"""Kubernetes API / kubectl bridge (stub)."""

from typing import Any

import httpx

from app.tools.base import BaseTool, ToolContext


class KubernetesTool(BaseTool):
    def __init__(self, control_plane_url: str | None = None) -> None:
        super().__init__("kubernetes")
        self.control_plane_url = control_plane_url

    async def invoke(self, payload: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        if not self.control_plane_url:
            return {
                "ok": False,
                "message": "Kubernetes control_plane_url não configurado.",
                "tenant_id": str(ctx.tenant_id),
            }
        async with httpx.AsyncClient(timeout=ctx.timeout_seconds) as client:
            r = await client.post(
                f"{self.control_plane_url.rstrip('/')}/v1/tools/exec",
                json=payload,
            )
            return {"ok": r.is_success, "status_code": r.status_code, "body": r.text[:4000]}
