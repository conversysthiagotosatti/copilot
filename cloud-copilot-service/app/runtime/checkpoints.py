"""Checkpoint + Redis workflow state helpers."""

from __future__ import annotations

import json
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

from app.config.settings import get_settings


def get_checkpointer() -> MemorySaver:
    return MemorySaver()


async def redis_save_workflow_state(
    workflow_id: str,
    tenant_id: str,
    state: dict[str, Any],
    *,
    ttl_seconds: int = 86400,
) -> None:
    settings = get_settings()
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.redis_url, decode_responses=True)
        key = f"runtime:wf:{tenant_id}:{workflow_id}"
        await client.set(key, json.dumps(state, default=str), ex=ttl_seconds)
        await client.aclose()
    except Exception:
        pass


async def redis_load_workflow_state(workflow_id: str, tenant_id: str) -> dict[str, Any] | None:
    settings = get_settings()
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.redis_url, decode_responses=True)
        key = f"runtime:wf:{tenant_id}:{workflow_id}"
        raw = await client.get(key)
        await client.aclose()
        return json.loads(raw) if raw else None
    except Exception:
        return None
