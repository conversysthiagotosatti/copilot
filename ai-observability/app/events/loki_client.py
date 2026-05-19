"""Push structured logs to Loki."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.config.settings import get_settings
from app.logging.structured import get_logger

logger = get_logger(__name__)


async def push_log(fields: dict[str, Any]) -> None:
    s = get_settings()
    if not s.loki_enabled:
        return
    ts = str(int(time.time() * 1_000_000_000))
    tenant = str(fields.get("tenant_id", "unknown"))
    stream = {
        "stream": {
            "service": str(fields.get("service", "ai-observability")),
            "tenant_id": tenant,
            "severity": str(fields.get("severity", "info")),
        },
        "values": [[ts, __import__("json").dumps(fields, ensure_ascii=False)]],
    }
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.post(s.loki_url, json={"streams": [stream]})
    except Exception as exc:
        logger.debug("loki_push_skipped", error=str(exc))
