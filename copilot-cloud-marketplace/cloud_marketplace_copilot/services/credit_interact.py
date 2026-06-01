"""Interação de crédito para chat Django, playground e FastAPI."""

from __future__ import annotations

import time
from typing import Any

from django.contrib.auth.models import AbstractBaseUser
from django.utils import timezone

from cloud_marketplace_copilot.models import CopilotMessage, CopilotSession
from cloud_marketplace_copilot.services.credit_agent import CreditAgent
from cloud_marketplace_copilot.services.credit_session import resolve_credit_session
from cloud_marketplace_copilot.services.observability_report import report_credit_agent_execution
from cloud_marketplace_copilot.services.token_usage import rough_token_estimate


def run_credit_interact(
    *,
    message: str,
    cliente_id: int,
    user: AbstractBaseUser | None = None,
    bearer_token: str | None = None,
    session_id: int | None = None,
    external_session_id: str | None = None,
    module: str | None = None,
    persist_messages: bool = True,
) -> dict[str, Any]:
    """
    Tenta tratar a mensagem como operação de crédito.
    Retorna {"handled": False} ou {"handled": True, ...payload do agente...}.
    """
    message = (message or "").strip()
    if not message:
        return {"handled": False}

    t0 = time.perf_counter()
    session = resolve_credit_session(
        cliente_id=cliente_id,
        session_id=session_id,
        external_session_id=external_session_id,
        user_id=user.pk if user and user.pk else None,
        module=module,
        title=message[:80],
    )

    payload = CreditAgent().handle(
        message=message,
        cliente_id=cliente_id,
        session=session,
        user=user,
        bearer_token=bearer_token,
    )
    if not payload:
        return {"handled": False, "session_id": session.pk}

    if persist_messages:
        consulted_at = timezone.now()
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.USER,
            content=message,
            tokens=rough_token_estimate(message),
            llm_model="",
            consulted_at=consulted_at,
            metadata={"intent": "credit_add", "engine": "credit_agent"},
        )
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.ASSISTANT,
            content=payload.get("reply", ""),
            tokens=rough_token_estimate(payload.get("reply", "")),
            llm_model="credit_agent",
            consulted_at=consulted_at,
            metadata={
                "engine": "credit_agent",
                "intent": "credit_add",
                "credit_action": payload.get("credit_action"),
            },
        )

    credit_meta = {k: v for k, v in payload.items() if k != "reply"}
    report_credit_agent_execution(
        cliente_id=cliente_id,
        session_id=session.pk,
        external_session_id=external_session_id,
        action=str(payload.get("credit_action") or "interact"),
        latency_ms=int((time.perf_counter() - t0) * 1000),
        success=True,
        amount=credit_meta.get("amount"),
        reply=payload.get("reply"),
        metadata={"credit_action": payload.get("credit_action")},
    )
    return {
        "handled": True,
        "session_id": session.pk,
        "cliente_id": cliente_id,
        "engine": "credit_agent",
        "intent": "credit_add",
        "reply": payload.get("reply", ""),
        "credit": credit_meta,
    }


def run_credit_confirm(
    *,
    cliente_id: int,
    amount: float,
    user: AbstractBaseUser | None = None,
    bearer_token: str | None = None,
    session_id: int | None = None,
    external_session_id: str | None = None,
    confirm_token: str | None = None,
    persist_messages: bool = True,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    session = resolve_credit_session(
        cliente_id=cliente_id,
        session_id=session_id,
        external_session_id=external_session_id,
        user_id=user.pk if user and user.pk else None,
    )
    payload = CreditAgent().confirm(
        session=session,
        cliente_id=cliente_id,
        amount=amount,
        user=user,
        bearer_token=bearer_token,
        confirm_token=confirm_token,
        original_message="Confirmação de crédito",
    )
    if persist_messages:
        consulted_at = timezone.now()
        msg = f"[Confirmar crédito {amount:g}]"
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.USER,
            content=msg,
            tokens=rough_token_estimate(msg),
            llm_model="",
            consulted_at=consulted_at,
            metadata={"intent": "credit_add", "engine": "credit_agent"},
        )
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.ASSISTANT,
            content=payload.get("reply", ""),
            tokens=rough_token_estimate(payload.get("reply", "")),
            llm_model="credit_agent",
            consulted_at=consulted_at,
            metadata={
                "engine": "credit_agent",
                "credit_action": payload.get("credit_action"),
            },
        )

    credit_meta = {k: v for k, v in payload.items() if k != "reply"}
    report_credit_agent_execution(
        cliente_id=cliente_id,
        session_id=session.pk,
        external_session_id=external_session_id,
        action=str(payload.get("credit_action") or "confirm"),
        latency_ms=int((time.perf_counter() - t0) * 1000),
        success=payload.get("credit_action") != "failed",
        amount=amount,
        reply=payload.get("reply"),
        metadata=credit_meta,
    )
    return {
        "handled": True,
        "session_id": session.pk,
        "cliente_id": cliente_id,
        "engine": "credit_agent",
        "intent": "credit_add",
        "reply": payload.get("reply", ""),
        "credit": credit_meta,
    }


def run_credit_cancel(
    *,
    cliente_id: int,
    session_id: int | None = None,
    external_session_id: str | None = None,
    persist_messages: bool = True,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    session = resolve_credit_session(
        cliente_id=cliente_id,
        session_id=session_id,
        external_session_id=external_session_id,
    )
    payload = CreditAgent().cancel(session=session, cliente_id=cliente_id)
    if persist_messages:
        consulted_at = timezone.now()
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.USER,
            content="[Cancelar crédito]",
            tokens=rough_token_estimate("[Cancelar crédito]"),
            llm_model="",
            consulted_at=consulted_at,
            metadata={"intent": "credit_add", "engine": "credit_agent"},
        )
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.ASSISTANT,
            content=payload.get("reply", ""),
            tokens=rough_token_estimate(payload.get("reply", "")),
            llm_model="credit_agent",
            consulted_at=consulted_at,
            metadata={"engine": "credit_agent", "credit_action": payload.get("credit_action")},
        )
    credit_meta = {k: v for k, v in payload.items() if k != "reply"}
    report_credit_agent_execution(
        cliente_id=cliente_id,
        session_id=session.pk,
        external_session_id=external_session_id,
        action="cancel",
        latency_ms=int((time.perf_counter() - t0) * 1000),
        success=True,
        reply=payload.get("reply"),
        metadata=credit_meta,
    )
    return {
        "handled": True,
        "session_id": session.pk,
        "cliente_id": cliente_id,
        "engine": "credit_agent",
        "reply": payload.get("reply", ""),
        "credit": credit_meta,
    }
