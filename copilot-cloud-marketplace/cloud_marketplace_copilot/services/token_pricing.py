"""Tabela de preco USD por milhao de tokens e calculo de custo por mensagem."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone

from cloud_marketplace_copilot.models import LlmTokenPrice


@dataclass(frozen=True)
class PriceSnapshot:
    model_key: str
    display_name: str
    input_usd_per_1m: Decimal
    output_usd_per_1m: Decimal
    currency: str = "USD"

    def to_metadata(self) -> dict:
        return {
            "model_key": self.model_key,
            "display_name": self.display_name,
            "input_usd_per_1m": str(self.input_usd_per_1m),
            "output_usd_per_1m": str(self.output_usd_per_1m),
            "currency": self.currency,
        }


def resolve_token_price(model: str | None, at: datetime | None = None) -> PriceSnapshot | None:
    """Retorna a linha vigente da tabela para o modelo na data/hora da consulta."""
    when = at or timezone.now()
    base_qs = LlmTokenPrice.objects.filter(
        active=True,
        effective_from__lte=when,
    ).filter(Q(effective_until__isnull=True) | Q(effective_until__gt=when))

    m = (model or "").strip().lower()
    if m:
        exact = base_qs.filter(model_key__iexact=m).order_by("-effective_from").first()
        if exact:
            return _row_to_snapshot(exact)
        for row in base_qs.order_by("-model_key"):
            key = row.model_key.lower()
            if key and key in m:
                return _row_to_snapshot(row)

    fallback = base_qs.filter(model_key__iexact="default").order_by("-effective_from").first()
    if fallback:
        return _row_to_snapshot(fallback)
    return None


def estimate_llm_cost_usd(
    model: str | None,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    *,
    at: datetime | None = None,
) -> tuple[Decimal | None, PriceSnapshot | None]:
    pt = int(prompt_tokens or 0)
    ct = int(completion_tokens or 0)
    if pt <= 0 and ct <= 0:
        return None, None

    price = resolve_token_price(model, at=at)
    if price is None:
        return None, None

    cost = (Decimal(pt) / Decimal(1_000_000)) * price.input_usd_per_1m
    cost += (Decimal(ct) / Decimal(1_000_000)) * price.output_usd_per_1m
    return cost.quantize(Decimal("0.000001")), price


def _row_to_snapshot(row: LlmTokenPrice) -> PriceSnapshot:
    return PriceSnapshot(
        model_key=row.model_key,
        display_name=row.display_name,
        input_usd_per_1m=row.input_usd_per_1m,
        output_usd_per_1m=row.output_usd_per_1m,
        currency=row.currency,
    )
