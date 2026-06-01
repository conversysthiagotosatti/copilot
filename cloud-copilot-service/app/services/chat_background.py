"""Non-blocking chat persistence and observability reporting."""

from __future__ import annotations

import asyncio
from typing import Any

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.repositories.chat_persistence import record_chat_turn
from app.schemas.chat import ChatRequest
from app.utils.observability_reporter import report_chat_to_observability

logger = get_logger(__name__)


async def finalize_chat_turn(
    *,
    req: ChatRequest,
    user_text: str,
    reply: str,
    model: str | None,
    latency_ms: int,
    status_code: int,
    outcome: str,
    gated_reason: str | None,
    citations: list[str],
    prompt_tokens: int | None,
    completion_tokens: int | None,
    total_tokens: int | None,
    rag_latency_ms: int | None = None,
    llm_latency_ms: int | None = None,
    llm_context: str | None = None,
    user_images: list[dict] | None = None,
    user_documents: list[dict] | None = None,
    rag_composition: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> None:
    s = settings or get_settings()
    try:
        await record_chat_turn(
            req,
            user_text=user_text,
            reply=reply,
            model_used=model,
            latency_ms=latency_ms,
            status_code=status_code,
            outcome=outcome,
            gated_reason=gated_reason,
            citations=citations,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            llm_context=llm_context,
            user_images=user_images,
            user_documents=user_documents,
            rag_composition=rag_composition,
        )
    except Exception as exc:
        logger.warning("chat_persistence_background_failed", error=str(exc))
    try:
        await report_chat_to_observability(
            req,
            model=model,
            latency_ms=latency_ms,
            rag_latency_ms=rag_latency_ms,
            llm_latency_ms=llm_latency_ms,
            input_tokens=prompt_tokens,
            output_tokens=completion_tokens,
            outcome=outcome,
            reply=reply,
            gated_reason=gated_reason,
            citations=citations,
            settings=s,
        )
    except Exception as exc:
        logger.warning("observability_background_failed", error=str(exc))


def schedule_finalize(**kwargs: Any) -> None:
    asyncio.create_task(finalize_chat_turn(**kwargs))
