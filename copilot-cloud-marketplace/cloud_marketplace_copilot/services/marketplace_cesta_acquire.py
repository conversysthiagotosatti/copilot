"""Inclusão de produtos do catálogo na cesta do cliente (monólito conversys_apps)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import connections, transaction
from django.utils import timezone

logger = logging.getLogger(__name__)


class CestaOperationError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True, slots=True)
class CestaAddResult:
    cliente_id: int
    catalogo_produto_id: int
    cesta_item_id: int | None
    produto: str
    already_in_cesta: bool
    units_in_cesta: int
    added_units: int
    source: str


def _conversys_configured() -> bool:
    return "conversys_apps" in settings.DATABASES


def _is_active_value(value: Any) -> bool:
    """Interpret ativo from DB row (boolean or legacy string/int)."""
    if value is True:
        return True
    if value is False or value is None:
        return False
    if isinstance(value, (int, float)):
        return int(value) == 1
    return str(value).strip().lower() in ("true", "t", "1", "yes")


def _fetch_produto_label(cursor, catalogo_produto_id: int) -> str:
    cursor.execute(
        """
        SELECT descricao_curta FROM "CatalogoProdutos"
        WHERE id = %s AND ativo IS TRUE
        """,
        [catalogo_produto_id],
    )
    row = cursor.fetchone()
    if not row:
        raise CestaOperationError(
            "produto_not_found",
            f"Produto {catalogo_produto_id} não encontrado ou inativo no catálogo.",
        )
    return str(row[0] or "").strip() or f"Produto #{catalogo_produto_id}"


def _count_active_units(cursor, cliente_id: int, catalogo_produto_id: int) -> int:
    cursor.execute(
        """
        SELECT COUNT(*) FROM "MarketplaceCestaClienteItem"
        WHERE cliente_id = %s AND catalogo_produto_id = %s
          AND ativo IS TRUE
        """,
        [cliente_id, catalogo_produto_id],
    )
    row = cursor.fetchone()
    return int(row[0] or 0) if row else 0


def _cesta_columns(cursor) -> set[str]:
    cursor.execute(
        """
        SELECT a.attname
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = current_schema()
          AND c.relname = 'MarketplaceCestaClienteItem'
          AND a.attnum > 0
          AND NOT a.attisdropped
        """
    )
    cols = {str(r[0]) for r in cursor.fetchall()}
    if cols:
        return cols
    cursor.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name ILIKE 'MarketplaceCestaClienteItem'
        """
    )
    return {str(r[0]) for r in cursor.fetchall()}


def _insert_cesta_item(
    cursor,
    *,
    cliente_id: int,
    catalogo_produto_id: int,
    now,
    vigencia_fim,
) -> int:
    cols = _cesta_columns(cursor)
    if not cols:
        raise CestaOperationError(
            "cesta_schema_missing",
            'Tabela "MarketplaceCestaClienteItem" não encontrada no conversys_apps.',
        )

    field_values: list[tuple[str, Any]] = [
        ("cliente_id", cliente_id),
        ("catalogo_produto_id", catalogo_produto_id),
        ("ativo", True),
        ("vigencia_inicio", now.date()),
        ("vigencia_fim", vigencia_fim.date()),
    ]
    if "virtual_machine_id" in cols:
        field_values.append(("virtual_machine_id", None))
    if "criado_em" in cols:
        field_values.append(("criado_em", now))
    if "atualizado_em" in cols:
        field_values.append(("atualizado_em", now))
    if "created_at" in cols and "criado_em" not in cols:
        field_values.append(("created_at", now))
    if "updated_at" in cols and "atualizado_em" not in cols:
        field_values.append(("updated_at", now))

    names = ", ".join(f'"{name}"' for name, _ in field_values)
    placeholders = ", ".join(["%s"] * len(field_values))
    params = [val for _, val in field_values]
    sql = (
        f'INSERT INTO "MarketplaceCestaClienteItem" ({names}) '
        f"VALUES ({placeholders}) RETURNING id"
    )

    sid = transaction.savepoint(using="conversys_apps")
    try:
        cursor.execute(sql, params)
        ret = cursor.fetchone()
        if not ret:
            raise CestaOperationError("cesta_insert_failed", "INSERT não retornou id.")
        transaction.savepoint_commit(sid, using="conversys_apps")
        return int(ret[0])
    except Exception as exc:
        transaction.savepoint_rollback(sid, using="conversys_apps")
        logger.warning("cesta_insert_failed sql=%s error=%s", sql, exc)
        raise CestaOperationError(
            "cesta_insert_failed",
            f"Não foi possível gravar na cesta: {exc}",
        ) from exc


def add_product_to_cesta(
    *,
    cliente_id: int,
    catalogo_produto_id: int,
) -> CestaAddResult:
    if not _conversys_configured():
        raise CestaOperationError(
            "monolith_db_missing",
            "Banco conversys_apps não configurado (CONVERSYS_APPS_DATABASE_URL).",
        )

    now = timezone.now()
    vigencia_fim = now + timedelta(days=365)

    with transaction.atomic(using="conversys_apps"):
        conn = connections["conversys_apps"]
        with conn.cursor() as cursor:
            produto = _fetch_produto_label(cursor, catalogo_produto_id)
            active_before = _count_active_units(cursor, cliente_id, catalogo_produto_id)
            had_in_cesta = active_before > 0

            if active_before == 0:
                cursor.execute(
                    """
                    SELECT id, ativo FROM "MarketplaceCestaClienteItem"
                    WHERE cliente_id = %s AND catalogo_produto_id = %s
                    ORDER BY id DESC
                    LIMIT 1
                    """,
                    [cliente_id, catalogo_produto_id],
                )
                row = cursor.fetchone()
                if row and not _is_active_value(row[1]):
                    item_id = int(row[0])
                    sid = transaction.savepoint(using="conversys_apps")
                    try:
                        update_cols = _cesta_columns(cursor)
                        if "atualizado_em" in update_cols:
                            cursor.execute(
                                """
                                UPDATE "MarketplaceCestaClienteItem"
                                SET ativo = true, vigencia_inicio = %s, vigencia_fim = %s,
                                    atualizado_em = %s
                                WHERE id = %s
                                """,
                                [now.date(), vigencia_fim.date(), now, item_id],
                            )
                        else:
                            cursor.execute(
                                """
                                UPDATE "MarketplaceCestaClienteItem"
                                SET ativo = true, vigencia_inicio = %s, vigencia_fim = %s
                                WHERE id = %s
                                """,
                                [now.date(), vigencia_fim.date(), item_id],
                            )
                        transaction.savepoint_commit(sid, using="conversys_apps")
                    except Exception as exc:
                        transaction.savepoint_rollback(sid, using="conversys_apps")
                        raise CestaOperationError(
                            "cesta_reactivate_failed",
                            f"Não foi possível reativar item na cesta: {exc}",
                        ) from exc

                    return CestaAddResult(
                        cliente_id=cliente_id,
                        catalogo_produto_id=catalogo_produto_id,
                        cesta_item_id=item_id,
                        produto=produto,
                        already_in_cesta=False,
                        units_in_cesta=1,
                        added_units=1,
                        source="conversys_db_reactivated",
                    )

            item_id = _insert_cesta_item(
                cursor,
                cliente_id=cliente_id,
                catalogo_produto_id=catalogo_produto_id,
                now=now,
                vigencia_fim=vigencia_fim,
            )
            units_after = active_before + 1
            return CestaAddResult(
                cliente_id=cliente_id,
                catalogo_produto_id=catalogo_produto_id,
                cesta_item_id=item_id,
                produto=produto,
                already_in_cesta=had_in_cesta,
                units_in_cesta=units_after,
                added_units=1,
                source="conversys_db_extra_unit" if had_in_cesta else "conversys_db",
            )


def cesta_add_api_payload(result: CestaAddResult) -> dict[str, Any]:
    if result.already_in_cesta and result.added_units:
        reply = (
            f'Mais {result.added_units} unidade(s) de "{result.produto}" '
            f"adicionada(s) à cesta (total: {result.units_in_cesta})."
        )
    else:
        reply = f'"{result.produto}" foi adicionado à sua cesta com sucesso.'

    return {
        "ok": True,
        "cliente_id": result.cliente_id,
        "catalogo_produto_id": result.catalogo_produto_id,
        "cesta_item_id": result.cesta_item_id,
        "produto": result.produto,
        "already_in_cesta": result.already_in_cesta,
        "units_in_cesta": result.units_in_cesta,
        "added_units": result.added_units,
        "source": result.source,
        "reply": reply,
    }
