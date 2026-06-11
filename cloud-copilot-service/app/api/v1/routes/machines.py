"""Confirmação de operações em máquinas (proxy para marketplace)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config.settings import get_settings
from app.security.rbac import Permission, TenantContext, require_permissions
from app.services.marketplace_machine import cancel_machine, confirm_machine

router = APIRouter(prefix="/chat", tags=["chat"])


class MachineConfirmBody(BaseModel):
    cliente_id: int = Field(ge=1)
    external_session_id: str = Field(min_length=1, max_length=256)
    session_id: int | None = None
    confirm_token: str | None = None


class MachineCancelBody(BaseModel):
    cliente_id: int = Field(ge=1)
    external_session_id: str = Field(min_length=1, max_length=256)
    session_id: int | None = None


@router.post("/machines/confirm")
async def chat_machines_confirm(
    body: MachineConfirmBody,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
) -> dict[str, Any]:
    try:
        return await confirm_machine(
            cliente_id=body.cliente_id,
            external_session_id=body.external_session_id,
            session_id=body.session_id,
            confirm_token=body.confirm_token,
            settings=get_settings(),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao confirmar operacao: {exc}") from exc


@router.post("/machines/cancel")
async def chat_machines_cancel(
    body: MachineCancelBody,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
) -> dict[str, Any]:
    try:
        return await cancel_machine(
            cliente_id=body.cliente_id,
            external_session_id=body.external_session_id,
            session_id=body.session_id,
            settings=get_settings(),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao cancelar operacao: {exc}") from exc
