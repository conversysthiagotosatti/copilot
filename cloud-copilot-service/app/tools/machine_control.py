"""Tool HTTP para controle de instancias (Morpheus / Conversys)."""

from __future__ import annotations

from typing import Any

import httpx

from app.config.settings import get_settings
from app.tools.base import BaseTool, ToolContext


class MachineControlTool(BaseTool):
    def __init__(self) -> None:
        super().__init__("machine_control")
        s = get_settings()
        self.conversys_base = (
            f"{(getattr(s, 'conversys_api_base_url', None) or 'http://127.0.0.1:8000').rstrip('/')}"
            f"{(getattr(s, 'conversys_api_prefix', None) or '/api/v1')}"
        )
        self.morpheus_base = (getattr(s, "morpheus_api_base_url", None) or "").rstrip("/")
        self.morpheus_token = getattr(s, "morpheus_api_token", None)
        if self.morpheus_token and hasattr(self.morpheus_token, "get_secret_value"):
            self.morpheus_token = self.morpheus_token.get_secret_value()

    async def invoke(self, payload: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        action = str(payload.get("action") or "").lower().strip()
        vm_id = payload.get("vm_id")
        source = str(payload.get("source") or "cloud_vm")
        cliente_id = payload.get("cliente_id") or ctx.metadata.get("cliente_id")

        if action not in ("start", "stop", "restart", "ssh"):
            return {"ok": False, "message": f"Acao invalida: {action}"}
        if vm_id is None:
            return {"ok": False, "message": "vm_id obrigatorio."}

        body: dict[str, Any] = {"action": action, "source": source}
        if cliente_id is not None:
            body["cliente_id"] = cliente_id

        async with httpx.AsyncClient(timeout=ctx.timeout_seconds) as client:
            if action == "ssh":
                url = f"{self.conversys_base}/cloud/vms/{vm_id}/ssh/"
                r = await client.post(url, json=body)
            else:
                url = f"{self.conversys_base}/cloud/vms/{vm_id}/action/"
                r = await client.post(url, json=body)

            if r.is_success:
                return {"ok": True, "status_code": r.status_code, "body": r.json() if r.content else {}}

            if self.morpheus_base and self.morpheus_token and action != "ssh":
                headers = {
                    "Authorization": f"Bearer {self.morpheus_token}",
                    "Content-Type": "application/json",
                }
                for path, method in (
                    (f"/api/instances/{vm_id}/{action}", "POST"),
                    (f"/api/instances/{vm_id}/actions", "POST"),
                ):
                    mr = await client.request(
                        method,
                        f"{self.morpheus_base}{path}",
                        headers=headers,
                        json={"action": action} if path.endswith("/actions") else None,
                    )
                    if mr.is_success:
                        return {
                            "ok": True,
                            "source": "morpheus_api",
                            "status_code": mr.status_code,
                            "body": mr.json() if mr.content else {},
                        }

            return {"ok": False, "status_code": r.status_code, "body": r.text[:2000]}
