"""Terraform CLI tool (async subprocess wrapper; paths validated upstream)."""

from typing import Any

from app.tools.base import BaseTool, ToolContext


class TerraformCliTool(BaseTool):
    def __init__(self) -> None:
        super().__init__("terraform_cli")

    async def invoke(self, payload: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        import asyncio

        cmd = payload.get("argv")
        cwd = payload.get("cwd")
        if not isinstance(cmd, list) or not cmd:
            return {"ok": False, "error": "argv (list[str]) é obrigatório"}
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": (stdout or b"").decode(errors="replace")[-200_000:],
            "stderr": (stderr or b"").decode(errors="replace")[-200_000:],
            "tenant_id": str(ctx.tenant_id),
        }
