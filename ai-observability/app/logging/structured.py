"""Structured JSON logging (Loki-ready)."""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

from app.telemetry.context import get_context


def _add_context(_, __, event_dict: dict[str, Any]) -> dict[str, Any]:
    ctx = get_context()
    if ctx:
        event_dict.update(ctx.as_dict())
    return event_dict


def configure_logging(*, json_logs: bool = True, level: str = "INFO") -> None:
    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        _add_context,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]
    if json_logs:
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, level.upper(), logging.INFO)),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None):
    return structlog.get_logger(name or "ai-observability")
