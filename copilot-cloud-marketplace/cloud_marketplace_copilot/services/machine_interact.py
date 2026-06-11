"""Interação de controle de máquinas para chat Django, playground e FastAPI."""

from __future__ import annotations

import time
from typing import Any

from django.contrib.auth.models import AbstractBaseUser
from django.utils import timezone

from cloud_marketplace_copilot.models import CopilotMessage, CopilotSession
from cloud_marketplace_copilot.services.credit_session import resolve_credit_session
from cloud_marketplace_copilot.services.machine_agent import MachineAgent
from cloud_marketplace_copilot.services.token_usage import rough_token_estimate


def run_machine_interact(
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

    payload = MachineAgent().handle(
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
            metadata={"intent": "machine_control", "engine": "machine_agent"},
        )
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.ASSISTANT,
            content=payload.get("reply", ""),
            tokens=rough_token_estimate(payload.get("reply", "")),
            llm_model="machine_agent",
            consulted_at=consulted_at,
            metadata={
                "engine": "machine_agent",
                "machine_action": payload.get("machine_action"),
            },
        )

    machine_meta = {k: v for k, v in payload.items() if k != "reply"}
    return {
        "handled": True,
        "session_id": session.pk,
        "cliente_id": cliente_id,
        "engine": "machine_agent",
        "intent": "machine_control",
        "reply": payload.get("reply", ""),
        "machine": machine_meta,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


def run_machine_confirm(
    *,
    cliente_id: int,
    user: AbstractBaseUser | None = None,
    bearer_token: str | None = None,
    session_id: int | None = None,
    external_session_id: str | None = None,
    confirm_token: str | None = None,
    persist_messages: bool = True,
) -> dict[str, Any]:
    session = resolve_credit_session(
        cliente_id=cliente_id,
        session_id=session_id,
        external_session_id=external_session_id,
        user_id=user.pk if user and user.pk else None,
    )
    payload = MachineAgent().confirm(
        session=session,
        cliente_id=cliente_id,
        user=user,
        bearer_token=bearer_token,
        confirm_token=confirm_token,
    )
    if persist_messages:
        consulted_at = timezone.now()
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.USER,
            content="[Confirmar operação na máquina]",
            tokens=rough_token_estimate("[Confirmar operação na máquina]"),
            llm_model="",
            consulted_at=consulted_at,
            metadata={"intent": "machine_control", "engine": "machine_agent"},
        )
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.ASSISTANT,
            content=payload.get("reply", ""),
            tokens=rough_token_estimate(payload.get("reply", "")),
            llm_model="machine_agent",
            consulted_at=consulted_at,
            metadata={"engine": "machine_agent", "machine_action": payload.get("machine_action")},
        )
    machine_meta = {k: v for k, v in payload.items() if k != "reply"}
    return {
        "handled": True,
        "session_id": session.pk,
        "cliente_id": cliente_id,
        "engine": "machine_agent",
        "reply": payload.get("reply", ""),
        "machine": machine_meta,
    }


def run_machine_cancel(
    *,
    cliente_id: int,
    session_id: int | None = None,
    external_session_id: str | None = None,
    persist_messages: bool = True,
) -> dict[str, Any]:
    session = resolve_credit_session(
        cliente_id=cliente_id,
        session_id=session_id,
        external_session_id=external_session_id,
    )
    payload = MachineAgent().cancel(session=session, cliente_id=cliente_id)
    if persist_messages:
        consulted_at = timezone.now()
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.USER,
            content="[Cancelar operação na máquina]",
            tokens=rough_token_estimate("[Cancelar operação na máquina]"),
            llm_model="",
            consulted_at=consulted_at,
            metadata={"intent": "machine_control", "engine": "machine_agent"},
        )
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.ASSISTANT,
            content=payload.get("reply", ""),
            tokens=rough_token_estimate(payload.get("reply", "")),
            llm_model="machine_agent",
            consulted_at=consulted_at,
            metadata={"engine": "machine_agent", "machine_action": payload.get("machine_action")},
        )
    machine_meta = {k: v for k, v in payload.items() if k != "reply"}
    return {
        "handled": True,
        "session_id": session.pk,
        "cliente_id": cliente_id,
        "engine": "machine_agent",
        "reply": payload.get("reply", ""),
        "machine": machine_meta,
    }
