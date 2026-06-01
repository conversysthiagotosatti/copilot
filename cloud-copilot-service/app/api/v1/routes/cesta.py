"""Adicionar produtos à cesta do cliente (proxy marketplace)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config.settings import get_settings
from app.security.rbac import Permission, TenantContext, require_permissions
from app.services.marketplace_cesta_client import add_product_to_cesta

router = APIRouter(prefix="/chat", tags=["chat"])


class CestaAddBody(BaseModel):
    cliente_id: int = Field(ge=1)
    catalogo_produto_id: int = Field(ge=1)


@router.post("/cesta/add")
async def chat_cesta_add(
    body: CestaAddBody,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
) -> dict[str, Any]:
    try:
        return await add_product_to_cesta(
            cliente_id=body.cliente_id,
            catalogo_produto_id=body.catalogo_produto_id,
            settings=get_settings(),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao adicionar à cesta: {exc}") from exc
