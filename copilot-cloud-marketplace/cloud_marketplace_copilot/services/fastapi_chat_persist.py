"""Persistencia de turnos vindos do cloud-copilot-service (FastAPI)."""

from __future__ import annotations

from typing import Any

from cloud_marketplace_copilot.models import (
    CopilotAuditLog,
    CopilotMessage,
    CopilotModule,
    CopilotSession,
    CopilotTrace,
)
from django.utils import timezone

from cloud_marketplace_copilot.services.message_images import attach_images_to_message
from cloud_marketplace_copilot.services.token_pricing import estimate_llm_cost_usd
from cloud_marketplace_copilot.services.token_usage import (
    normalize_llm_usage,
    rough_token_estimate,
)


def _normalize_module(module: str | None) -> str:
    mod = (module or "both").strip().lower()
    if mod in {c.value for c in CopilotModule}:
        return mod
    return CopilotModule.BOTH


def persist_fastapi_chat_turn(
    *,
    cliente_id: int,
    external_session_id: str,
    user_id: int | None,
    module: str | None,
    user_text: str,
    reply: str,
    model_used: str | None,
    latency_ms: int,
    status_code: int = 200,
    outcome: str = "success",
    gated_reason: str | None = None,
    citations: list[str] | None = None,
    intent: str = "general",
    engine: str = "openai",
    use_rag: bool = False,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    total_tokens: int | None = None,
    metadata: dict[str, Any] | None = None,
    llm_context: str | None = None,
    user_images: list[dict] | None = None,
    rag_composition: dict[str, Any] | None = None,
) -> dict[str, Any]:
    prompt_tokens, completion_tokens, total_tokens = normalize_llm_usage(
        prompt_tokens, completion_tokens, total_tokens
    )
    mod = _normalize_module(module)
    ext = (external_session_id or "default").strip()[:256]
    meta = dict(metadata or {})
    consulted_at = timezone.now()

    session: CopilotSession | None = None
    if ext:
        session = CopilotSession.objects.filter(
            cliente_id=cliente_id,
            external_session_id=ext,
        ).first()
    if session is None:
        session = CopilotSession.objects.create(
            cliente_id=cliente_id,
            user_id=user_id,
            external_session_id=ext,
            module=mod,
            title=(user_text or "")[:80],
        )

    user_meta: dict[str, Any] = {"intent": intent, "source": "fastapi", "token_estimate": True}
    if gated_reason:
        user_meta["gated"] = True
    user_msg = CopilotMessage.objects.create(
        session=session,
        role=CopilotMessage.Role.USER,
        content=user_text,
        tokens=rough_token_estimate(user_text),
        consulted_at=consulted_at,
        metadata=user_meta,
    )
    image_ids = attach_images_to_message(user_msg, user_images)
    if image_ids:
        user_meta["image_ids"] = image_ids
        user_msg.metadata = user_meta
        user_msg.save(update_fields=["metadata"])

    asst_meta: dict[str, Any] = {
        "engine": engine,
        "intent": intent,
        "gated_reason": gated_reason,
        "citations": citations or [],
        "source": "fastapi",
    }
    if prompt_tokens is not None or completion_tokens is not None:
        asst_meta["usage"] = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
        }

    cost_usd, price_snap = estimate_llm_cost_usd(
        model_used or engine,
        prompt_tokens,
        completion_tokens,
        at=consulted_at,
    )
    if price_snap:
        asst_meta["pricing"] = price_snap.to_metadata()
        if cost_usd is not None:
            asst_meta["pricing"]["estimated_cost_usd"] = str(cost_usd)
    if rag_composition:
        asst_meta["rag_composition"] = rag_composition
    asst_meta["consulted_at"] = consulted_at.isoformat()

    CopilotMessage.objects.create(
        session=session,
        role=CopilotMessage.Role.ASSISTANT,
        content=reply,
        llm_context=(llm_context or "")[:500000],
        tokens=total_tokens,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        llm_model=(model_used or engine or "")[:128],
        consulted_at=consulted_at,
        estimated_cost_usd=cost_usd,
        metadata=asst_meta,
    )

    trace_response: dict[str, Any] = {
        "reply_len": len(reply),
        "model": model_used,
        "gated_reason": gated_reason,
        "engine": engine,
    }
    if citations:
        trace_response["citations"] = citations[:16]
    if asst_meta.get("usage"):
        trace_response["usage"] = asst_meta["usage"]

    CopilotTrace.objects.create(
        cliente_id=cliente_id,
        session=session,
        endpoint="fastapi_chat",
        intent=intent,
        status_code=status_code,
        latency_ms=latency_ms,
        request_meta={
            "external_session_id": ext,
            "message_len": len(user_text),
            "module": mod,
            "use_rag": use_rag,
            "metadata": meta,
        },
        response_meta=trace_response,
    )

    level = CopilotAuditLog.Level.INFO
    if outcome == "error" or status_code >= 500:
        level = CopilotAuditLog.Level.ERROR
    elif gated_reason:
        level = CopilotAuditLog.Level.WARNING

    audit_action = "chat_gated_rag" if gated_reason else "fastapi_chat_completed"
    CopilotAuditLog.objects.create(
        cliente_id=cliente_id,
        source="fastapi_chat",
        level=level,
        message=f"{audit_action} cliente={cliente_id} intent={intent}",
        extra={
            "session_id": session.pk,
            "external_session_id": ext,
            "model": model_used,
            "outcome": outcome,
            "gated_reason": gated_reason,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
        },
    )

    return {
        "session_id": session.pk,
        "external_session_id": ext,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "consulted_at": consulted_at.isoformat(),
        "estimated_cost_usd": str(cost_usd) if cost_usd is not None else None,
    }
