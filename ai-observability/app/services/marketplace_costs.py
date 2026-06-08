"""Leitura da tabela de precos e mensagens com custo (marketplace DB)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from app.models.schemas import CostedMessageRow, TokenPriceRow
from app.repositories.postgres import get_session_factory


async def list_token_prices() -> list[TokenPriceRow]:
    factory = get_session_factory()
    try:
        async with factory() as db:
            rows = (
                await db.execute(
                    text(
                        """
                        SELECT model_key, display_name, input_usd_per_1m, output_usd_per_1m,
                               currency, active, effective_from, effective_until
                        FROM cloud_marketplace_copilot_llmtokenprice
                        WHERE active = true
                        ORDER BY model_key, effective_from DESC
                        """
                    )
                )
            ).fetchall()
    except Exception:
        return []
    return [
        TokenPriceRow(
            model_key=str(r[0]),
            display_name=str(r[1]),
            input_usd_per_1m=float(r[2]),
            output_usd_per_1m=float(r[3]),
            currency=str(r[4]),
            active=bool(r[5]),
            effective_from=r[6],
            effective_until=r[7],
        )
        for r in rows
    ]


async def list_costed_messages(
    cliente_id: str,
    limit: int = 25,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
) -> list[CostedMessageRow]:
    factory = get_session_factory()
    async with factory() as db:
        try:
            rows = (
                await db.execute(
                    text(
                        """
                        SELECT m.consulted_at, m.llm_model, m.prompt_tokens, m.completion_tokens,
                               m.estimated_cost_usd, m.metadata, s.cliente_id
                        FROM cloud_marketplace_copilot_copilotmessage m
                        JOIN cloud_marketplace_copilot_copilotsession s ON m.session_id = s.id
                        WHERE s.cliente_id = :cliente_id
                          AND m.role = 'assistant'
                          AND m.consulted_at IS NOT NULL
                          AND (:since IS NULL OR m.consulted_at >= :since)
                          AND (:until IS NULL OR m.consulted_at <= :until)
                        ORDER BY m.consulted_at DESC
                        LIMIT :lim
                        """
                    ),
                    {
                        "cliente_id": int(cliente_id),
                        "lim": limit,
                        "since": since,
                        "until": until,
                    },
                )
            ).fetchall()
        except Exception:
            return []

    out: list[CostedMessageRow] = []
    for r in rows:
        meta = _as_dict(r[5])
        pricing = _as_dict(meta.get("pricing"))
        out.append(
            CostedMessageRow(
                consulted_at=r[0],
                llm_model=str(r[1] or ""),
                prompt_tokens=int(r[2] or 0),
                completion_tokens=int(r[3] or 0),
                estimated_cost_usd=float(r[4]) if r[4] is not None else None,
                input_usd_per_1m=_float_or_none(pricing.get("input_usd_per_1m")),
                output_usd_per_1m=_float_or_none(pricing.get("output_usd_per_1m")),
                cliente_id=int(r[6]),
            )
        )
    return out


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _float_or_none(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
