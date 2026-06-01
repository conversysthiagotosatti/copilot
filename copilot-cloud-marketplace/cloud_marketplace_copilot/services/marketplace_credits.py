"""Operações de crédito no monólito marketplace (SaldoCliente + movimentação)."""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings
from django.db import connections, transaction
from django.utils import timezone

logger = logging.getLogger(__name__)


class CreditOperationError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True, slots=True)
class CreditAddResult:
    cliente_id: int
    amount: float
    saldo_anterior: float
    saldo_novo: float
    movimentacao_id: int | None
    source: str


def _parse_amount(text: str) -> float | None:
    """Extrai valor monetário de texto livre (pt-BR)."""
    t = text.replace("\u00a0", " ")
    m = re.search(
        r"(?:r\$\s*)?(\d+(?:[.,]\d{1,2})?|\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?)",
        t,
        re.IGNORECASE,
    )
    if not m:
        return None
    raw = m.group(1).strip()
    if "," in raw and "." in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif "," in raw:
        raw = raw.replace(",", ".")
    else:
        raw = raw.replace(".", "")
    try:
        val = float(Decimal(raw))
    except (InvalidOperation, ValueError):
        return None
    return val if val > 0 else None


def detect_credit_request(message: str) -> tuple[str, float | None] | None:
    """
    Retorna ('request', amount) | ('confirm', amount) | None.
    """
    m = (message or "").strip()
    low = m.lower()

    confirm = re.match(
        r"^(?:confirmo|confirmar|confirm)\s+(?:credito|crédito)?\s*(\d+(?:[.,]\d+)?)\s*$",
        low,
        re.IGNORECASE,
    )
    if confirm:
        amt = _parse_amount(confirm.group(1)) or _parse_amount(m)
        if amt:
            return "confirm", amt

    if re.search(r"confirmar\s+credito\s+\d", low):
        amt = _parse_amount(m)
        if amt:
            return "confirm", amt

    verbs = (
        r"(?:adicionar|adicione|adiciona|inserir|insira|insere|creditar|credite|credita|"
        r"carregar|carregue|carrega|depositar|deposite|deposita|lançar|lancar|lançe|lance|"
        r"incluir|inclua|inclui|recarregar|recarregue|recarrega|acrescentar|acrescente|"
        r"colocar|coloque|coloca|dar|dê|de|conceder|conceda)"
    )
    nouns = r"(?:créditos?|creditos?|saldo)"
    if re.search(rf"{verbs}.{{0,60}}{nouns}|{nouns}.{{0,60}}{verbs}", low):
        amt = _parse_amount(m)
        return "request", amt

    if re.search(rf"(?:quero|preciso|pode|gostaria)\s+.{0,40}{verbs}", low) and re.search(nouns, low):
        return "request", _parse_amount(m)

    if re.search(rf"{verbs}\s+(\d)", low) and re.search(nouns, low):
        return "request", _parse_amount(m)

    if re.search(nouns, low) and re.search(verbs, low):
        amt = _parse_amount(m)
        if amt is not None:
            return "request", amt

    # "5000 créditos" / "credito de 5000" sem verbo explícito
    if re.search(nouns, low):
        amt = _parse_amount(m)
        if amt is not None and re.search(
            r"\b(?:mais|extra|\+|valor|quantia|total)\b", low
        ):
            return "request", amt

    return None


def _conversys_configured() -> bool:
    return "conversys_apps" in settings.DATABASES


def add_credit_via_db(
    *,
    cliente_id: int,
    amount: float,
    descricao: str,
    actor: str,
) -> CreditAddResult:
    if not _conversys_configured():
        raise CreditOperationError(
            "monolith_db_missing",
            "Banco conversys_apps não configurado (CONVERSYS_APPS_DATABASE_URL).",
        )

    max_amt = float(getattr(settings, "CREDIT_AGENT_MAX_AMOUNT", 100_000))
    if amount <= 0 or amount > max_amt:
        raise CreditOperationError(
            "amount_out_of_range",
            f"Valor deve ser entre 0,01 e {max_amt:,.2f}.",
        )

    desc = (descricao or "").strip()[:500] or f"Crédito via Copilot — {actor}"

    with transaction.atomic(using="conversys_apps"):
        conn = connections["conversys_apps"]
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT credito_disponivel FROM "SaldoCliente"
                WHERE cliente_id = %s FOR UPDATE
                """,
                [cliente_id],
            )
            row = cursor.fetchone()
            saldo_anterior = float(row[0] or 0) if row else 0.0
            saldo_novo = saldo_anterior + amount

            if row:
                cursor.execute(
                    """
                    UPDATE "SaldoCliente"
                    SET credito_disponivel = %s, atualizado_em = %s
                    WHERE cliente_id = %s
                    """,
                    [saldo_novo, timezone.now(), cliente_id],
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO "SaldoCliente" (cliente_id, credito_disponivel, criado_em, atualizado_em)
                    VALUES (%s, %s, %s, %s)
                    """,
                    [cliente_id, saldo_novo, timezone.now(), timezone.now()],
                )

            mov_id: int | None = None
            try:
                cursor.execute(
                    """
                    INSERT INTO "MovimentacaoFinanceiraCliente"
                        (cliente_id, tipo, valor, descricao, saldo_apos_movimento, criado_em)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    [cliente_id, "credito", amount, desc, saldo_novo, timezone.now()],
                )
                ret = cursor.fetchone()
                mov_id = int(ret[0]) if ret else None
            except Exception as exc:
                logger.warning("movimentacao_insert_fallback: %s", exc)
                try:
                    cursor.execute(
                        """
                        INSERT INTO "MovimentacaoFinanceiraCliente"
                            (cliente_id, tipo, valor, descricao, saldo_apos_movimento, criado_em)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        [cliente_id, "credito", amount, desc, saldo_novo, timezone.now()],
                    )
                except Exception as exc2:
                    logger.error("movimentacao_insert_failed: %s", exc2)

    return CreditAddResult(
        cliente_id=cliente_id,
        amount=amount,
        saldo_anterior=saldo_anterior,
        saldo_novo=saldo_novo,
        movimentacao_id=mov_id,
        source="conversys_db",
    )


def try_add_credit_via_api(
    *,
    cliente_id: int,
    amount: float,
    descricao: str,
    bearer_token: str | None,
) -> CreditAddResult | None:
    """Tenta API do monólito; retorna None se rota não existir."""
    from cloud_marketplace_copilot.services.conversys_api import ConversysApiClient, ConversysApiError

    api = ConversysApiClient(bearer_token=bearer_token)
    paths = (
        ("/marketplace/adicionar-credito/", {"cliente": cliente_id, "valor": amount, "descricao": descricao}),
        ("/marketplace/creditar-cliente/", {"cliente_id": cliente_id, "valor": amount, "descricao": descricao}),
        ("/marketplace/movimentacoes-financeiras/", {"cliente": cliente_id, "tipo": "credito", "valor": amount, "descricao": descricao}),
    )
    for path, body in paths:
        try:
            data = api._post(path, json=body)
            if isinstance(data, dict):
                return CreditAddResult(
                    cliente_id=cliente_id,
                    amount=amount,
                    saldo_anterior=float(data.get("saldo_anterior") or 0),
                    saldo_novo=float(data.get("saldo_novo") or data.get("credito_disponivel") or 0),
                    movimentacao_id=data.get("movimentacao_id"),
                    source=f"conversys_api:{path}",
                )
        except ConversysApiError as e:
            if e.status_code in (404, 405):
                continue
            raise CreditOperationError("api_error", e.detail[:500]) from e
    return None


def add_credit(
    *,
    cliente_id: int,
    amount: float,
    descricao: str,
    actor: str,
    bearer_token: str | None = None,
) -> CreditAddResult:
    if getattr(settings, "CREDIT_AGENT_USE_API_FIRST", True) and bearer_token:
        try:
            via_api = try_add_credit_via_api(
                cliente_id=cliente_id,
                amount=amount,
                descricao=descricao,
                bearer_token=bearer_token,
            )
            if via_api:
                return via_api
        except CreditOperationError:
            raise
        except Exception as exc:
            logger.warning("credit_api_fallback_db: %s", exc)
    return add_credit_via_db(
        cliente_id=cliente_id,
        amount=amount,
        descricao=descricao,
        actor=actor,
    )


def new_confirmation_token() -> str:
    return uuid.uuid4().hex[:12]
