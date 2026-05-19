"""Ansible playbook execution wrapper."""

from __future__ import annotations

import asyncio
from typing import Any

from app.tools.base import BaseTool, ToolContext


class AnsibleTool(BaseTool):
    def __init__(self) -> None:
        super().__init__("ansible")

    async def invoke(self, payload: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        playbook = payload.get("playbook", "")
        inventory = payload.get("inventory")
        dry_run = payload.get("dry_run", True)
        if dry_run:
            return {
                "ok": True,
                "dry_run": True,
                "command": f"ansible-playbook {playbook}",
                "tenant_id": str(ctx.tenant_id),
            }
        cmd = ["ansible-playbook", playbook]
        if inventory:
            cmd.extend(["-i", str(inventory)])
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        return {
            "ok": proc.returncode == 0,
            "stdout": (stdout or b"").decode()[:8000],
            "stderr": (stderr or b"").decode()[:4000],
            "returncode": proc.returncode,
        }
