"""Confirmação de crédito (proxy para marketplace)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config.settings import get_settings
from app.security.rbac import Permission, TenantContext, require_permissions
from app.services.marketplace_credit import cancel_credit, confirm_credit

router = APIRouter(prefix="/chat", tags=["chat"])


class CreditConfirmBody(BaseModel):
    cliente_id: int = Field(ge=1)
    amount: float = Field(gt=0)
    external_session_id: str = Field(min_length=1, max_length=256)
    session_id: int | None = None
    confirm_token: str | None = None


class CreditCancelBody(BaseModel):
    cliente_id: int = Field(ge=1)
    external_session_id: str = Field(min_length=1, max_length=256)
    session_id: int | None = None


@router.post("/credits/confirm")
async def chat_credits_confirm(
    body: CreditConfirmBody,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
) -> dict[str, Any]:
    try:
        result = await confirm_credit(
            cliente_id=body.cliente_id,
            amount=body.amount,
            external_session_id=body.external_session_id,
            session_id=body.session_id,
            confirm_token=body.confirm_token,
            settings=get_settings(),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao confirmar crédito: {exc}") from exc
    return result


@router.post("/credits/cancel")
async def chat_credits_cancel(
    body: CreditCancelBody,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
) -> dict[str, Any]:
    try:
        return await cancel_credit(
            cliente_id=body.cliente_id,
            external_session_id=body.external_session_id,
            session_id=body.session_id,
            settings=get_settings(),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao cancelar crédito: {exc}") from exc
