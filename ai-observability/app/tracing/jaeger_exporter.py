"""Export spans to Jaeger collector (Thrift-over-HTTP JSON batch)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.config.settings import Settings, get_settings
from app.logging.structured import get_logger

logger = get_logger(__name__)


def _span_to_jaeger(span: dict[str, Any]) -> dict[str, Any]:
    tags = [{"key": k, "type": "string", "value": str(v)} for k, v in (span.get("tags") or {}).items()]
    return {
        "traceID": span["trace_id"],
        "spanID": span["span_id"],
        "operationName": span["operation_name"],
        "references": (
            [{"refType": "CHILD_OF", "traceID": span["trace_id"], "spanID": span["parent_span_id"]}]
            if span.get("parent_span_id")
            else []
        ),
        "startTime": span["start_time_us"],
        "duration": span["duration_us"],
        "tags": tags,
        "logs": span.get("logs") or [],
        "process": {"serviceName": span.get("service", "ai-observability"), "tags": []},
    }


async def export_spans(spans: list[dict[str, Any]], settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    if not s.jaeger_enabled or not spans:
        return False
    batch = {
        "data": [
            {
                "traceID": spans[0]["trace_id"],
                "spans": [_span_to_jaeger(sp) for sp in spans],
                "processes": {
                    "p1": {"serviceName": spans[0].get("service", "ai-observability"), "tags": []}
                },
            }
        ]
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.post(s.jaeger_collector_url, json=batch)
            if r.status_code >= 400:
                logger.warning("jaeger_export_failed", status=r.status_code, body=r.text[:200])
                return False
            return True
    except Exception as exc:
        logger.warning("jaeger_export_error", error=str(exc))
        return False


def now_us() -> int:
    return int(time.time() * 1_000_000)
