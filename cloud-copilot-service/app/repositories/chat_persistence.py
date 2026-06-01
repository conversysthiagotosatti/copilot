"""Persiste sessões, mensagens, traces e audit logs de chat no Postgres."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.models.orm import AuditLogORM, ChatMessageORM, ChatSessionORM, ChatTraceORM, TokenUsageORM
from app.repositories.postgres import get_session_factory
from app.schemas.chat import ChatRequest
from app.utils.context import get_optional_tenant

logger = get_logger(__name__)


def _rough_token_estimate(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 20) // 4)


def _normalize_usage(
    prompt_tokens: int | None,
    completion_tokens: int | None,
    total_tokens: int | None,
) -> tuple[int | None, int | None, int | None]:
    pt = int(prompt_tokens) if prompt_tokens is not None else None
    ct = int(completion_tokens) if completion_tokens is not None else None
    tt = int(total_tokens) if total_tokens is not None else None
    if tt is None and pt is not None and ct is not None:
        tt = pt + ct
    return pt, ct, tt


def chat_persistence_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    return bool(getattr(s, "chat_persistence_enabled", True))


def _metadata_cliente_id(req: ChatRequest, settings: Settings | None = None) -> int | None:
    raw = req.metadata.get("cliente_id")
    if raw is not None:
        try:
            return int(raw)
        except (TypeError, ValueError):
            pass
    s = settings or get_settings()
    default = getattr(s, "default_cliente_id", None)
    if default is not None:
        try:
            return int(default)
        except (TypeError, ValueError):
            pass
    return None


def _marketplace_persist_url(settings: Settings) -> str:
    explicit = (settings.marketplace_chat_persist_url or "").strip().rstrip("/")
    if explicit:
        return explicit
    base = (settings.marketplace_base_url or "").strip().rstrip("/")
    if base:
        return f"{base}/api/v1/copilot/fastapi/persist-chat/"
    return ""


def _detect_intent(message: str) -> str:
    m = (message or "").lower()
    if any(w in m for w in ("vm", "máquina", "maquina", "servidor")):
        return "vm"
    if any(w in m for w in ("preço", "preco", "custo", "fatura")):
        return "billing"
    if any(w in m for w in ("marketplace", "catálogo", "catalogo", "produto")):
        return "marketplace"
    return "general"


async def _get_or_create_session(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    external_session_id: str,
    user_id: str | None,
    title: str,
    extra_meta: dict[str, Any],
) -> ChatSessionORM:
    ext = (external_session_id or "default").strip()[:256]
    stmt = select(ChatSessionORM).where(
        ChatSessionORM.tenant_id == tenant_id,
        ChatSessionORM.external_session_id == ext,
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    meta = dict(extra_meta or {})
    if row:
        if title and not row.title:
            row.title = title[:512]
        merged = {**(row.metadata_ or {}), **meta}
        row.metadata_ = merged
        return row

    row = ChatSessionORM(
        tenant_id=tenant_id,
        external_session_id=ext,
        user_id=user_id,
        title=title[:512] if title else None,
        metadata_=meta,
    )
    db.add(row)
    await db.flush()
    return row


async def record_chat_turn(
    req: ChatRequest,
    *,
    user_text: str,
    reply: str,
    model_used: str | None,
    latency_ms: int,
    status_code: int = 200,
    outcome: str = "success",
    gated_reason: str | None = None,
    citations: list[str] | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    total_tokens: int | None = None,
    engine: str = "openai",
    llm_context: str | None = None,
    user_images: list[dict] | None = None,
    user_documents: list[dict] | None = None,
    rag_composition: dict[str, Any] | None = None,
) -> None:
    prompt_tokens, completion_tokens, total_tokens = _normalize_usage(
        prompt_tokens, completion_tokens, total_tokens
    )
    ctx = get_optional_tenant()
    user_id = (ctx.user_id if ctx else None) or str(req.metadata.get("user_id") or "") or None
    tenant_id = req.tenant_id
    intent = _detect_intent(user_text)
    settings = get_settings()
    cliente_id = _metadata_cliente_id(req, settings)

    async def _mirror() -> None:
        await _mirror_to_marketplace(
            req=req,
            user_text=user_text,
            reply=reply,
            model_used=model_used,
            latency_ms=latency_ms,
            status_code=status_code,
            outcome=outcome,
            gated_reason=gated_reason,
            citations=citations,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            engine=engine,
            intent=intent,
            cliente_id=cliente_id,
            user_id=user_id,
            llm_context=llm_context,
            user_images=user_images,
            user_documents=user_documents,
            rag_composition=rag_composition,
        )

    if not chat_persistence_enabled():
        await _mirror()
        return

    session_meta: dict[str, Any] = {
        "source": str(req.metadata.get("source") or "fastapi"),
        "module": str(req.metadata.get("module") or req.metadata.get("runtime") or ""),
        "use_rag": req.use_rag,
    }
    if cliente_id is not None:
        session_meta["cliente_id"] = cliente_id

    try:
        factory = get_session_factory()
        async with factory() as db:
            session_row = await _get_or_create_session(
                db,
                tenant_id=tenant_id,
                external_session_id=req.session_id,
                user_id=user_id,
                title=user_text[:80],
                extra_meta=session_meta,
            )

            user_meta: dict[str, Any] = {"intent": intent}
            if gated_reason:
                user_meta["gated"] = True
            db.add(
                ChatMessageORM(
                    tenant_id=tenant_id,
                    session_id=session_row.id,
                    role="user",
                    content=user_text,
                    tokens=_rough_token_estimate(user_text),
                    metadata_=user_meta,
                )
            )

            asst_meta: dict[str, Any] = {
                "engine": engine,
                "intent": intent,
                "gated_reason": gated_reason,
                "citations": citations or [],
            }
            if rag_composition:
                asst_meta["rag_composition"] = rag_composition
            if prompt_tokens is not None or completion_tokens is not None:
                asst_meta["usage"] = {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens,
                }

            asst_meta["llm_context_chars"] = len(llm_context or "")
            db.add(
                ChatMessageORM(
                    tenant_id=tenant_id,
                    session_id=session_row.id,
                    role="assistant",
                    content=reply,
                    tokens=total_tokens,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    llm_model=(model_used or "")[:128],
                    metadata_=asst_meta,
                )
            )

            trace_response: dict[str, Any] = {
                "reply_len": len(reply),
                "model": model_used,
                "gated_reason": gated_reason,
            }
            if citations:
                trace_response["citations"] = citations[:16]
            if asst_meta.get("usage"):
                trace_response["usage"] = asst_meta["usage"]

            db.add(
                ChatTraceORM(
                    tenant_id=tenant_id,
                    session_id=session_row.id,
                    endpoint="chat",
                    intent=intent,
                    status_code=status_code,
                    latency_ms=latency_ms,
                    request_meta={
                        "session_id": req.session_id,
                        "message_len": len(user_text),
                        "use_rag": req.use_rag,
                        "metadata": {k: v for k, v in req.metadata.items() if k != "openai_api_key"},
                    },
                    response_meta=trace_response,
                )
            )

            audit_action = "chat_gated_rag" if gated_reason else "chat_completed"
            db.add(
                AuditLogORM(
                    tenant_id=tenant_id,
                    source="chat",
                    action=audit_action,
                    outcome=outcome if not gated_reason else "blocked",
                    user_id=user_id,
                    resource="chat",
                    meta={
                        "session_id": req.session_id,
                        "db_session_id": str(session_row.id),
                        "model": model_used,
                        "intent": intent,
                        "gated_reason": gated_reason,
                    },
                )
            )

            if model_used and total_tokens and total_tokens > 0:
                db.add(
                    TokenUsageORM(
                        tenant_id=tenant_id,
                        user_id=user_id,
                        model=model_used[:128],
                        prompt_tokens=prompt_tokens or 0,
                        completion_tokens=completion_tokens or 0,
                        total_tokens=total_tokens,
                    )
                )

            await db.commit()
    except Exception as exc:
        logger.warning("chat_persistence_failed", error=str(exc), tenant_id=str(tenant_id))
    await _mirror()


async def _mirror_to_marketplace(
    *,
    req: ChatRequest,
    user_text: str,
    reply: str,
    model_used: str | None,
    latency_ms: int,
    status_code: int,
    outcome: str,
    gated_reason: str | None,
    citations: list[str] | None,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    total_tokens: int | None,
    engine: str,
    intent: str,
    cliente_id: int | None,
    user_id: str | None,
    llm_context: str | None = None,
    user_images: list[dict] | None = None,
    user_documents: list[dict] | None = None,
    rag_composition: dict[str, Any] | None = None,
) -> None:
    if cliente_id is None:
        logger.debug("marketplace_chat_persist_skipped", reason="no_cliente_id")
        return
    settings = get_settings()
    url = _marketplace_persist_url(settings)
    if not url:
        logger.debug("marketplace_chat_persist_skipped", reason="no_url")
        return
    token = (
        settings.marketplace_chat_persist_token.get_secret_value()
        if settings.marketplace_chat_persist_token
        else ""
    )
    if not token:
        logger.debug("marketplace_chat_persist_skipped", reason="no_token")
        return

    payload: dict[str, Any] = {
        "cliente_id": cliente_id,
        "external_session_id": req.session_id,
        "user_id": int(user_id) if user_id and str(user_id).isdigit() else None,
        "module": str(req.metadata.get("module") or req.metadata.get("runtime") or "both"),
        "user_text": user_text,
        "reply": reply,
        "model_used": model_used,
        "latency_ms": latency_ms,
        "status_code": status_code,
        "outcome": outcome,
        "gated_reason": gated_reason,
        "citations": citations or [],
        "intent": intent,
        "engine": engine,
        "use_rag": req.use_rag,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "llm_context": (llm_context or "")[:500000],
        "metadata": {k: v for k, v in req.metadata.items() if k != "openai_api_key"},
        "user_images": user_images or [],
        "user_documents": user_documents or [],
    }
    if rag_composition:
        payload["rag_composition"] = rag_composition
    try:
        import httpx

        headers = {"X-Copilot-Persist-Token": token, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code >= 400:
                logger.warning(
                    "marketplace_chat_persist_failed",
                    status=resp.status_code,
                    body=resp.text[:300],
                )
            else:
                django_sid = None
                try:
                    django_sid = resp.json().get("session_id")
                except Exception:
                    pass
                logger.info(
                    "marketplace_chat_persist_ok",
                    cliente_id=cliente_id,
                    session_id=req.session_id,
                    django_session_id=django_sid,
                )
    except Exception as exc:
        logger.warning("marketplace_chat_persist_error", error=str(exc))


async def record_chat_error(
    req: ChatRequest,
    *,
    user_text: str,
    latency_ms: int,
    error: str,
    status_code: int = 503,
) -> None:
    await record_chat_turn(
        req,
        user_text=user_text,
        reply=f"[erro] {error[:2000]}",
        model_used=None,
        latency_ms=latency_ms,
        status_code=status_code,
        outcome="error",
        engine="error",
    )
