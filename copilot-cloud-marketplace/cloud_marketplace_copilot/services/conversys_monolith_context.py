"""
Leitura direta das tabelas Cloud e Marketplace do monólito ambiente-conversys (PostgreSQL).

Expõe, por cliente, os dados das principais tabelas dos módulos cloud e marketplace
(além de catálogo global marketplace) sob conversys_monolith.cloud_tables e
conversys_monolith.marketplace_tables, mantendo chaves legadas para merge com vms/cesta/saldo.
"""

from __future__ import annotations

import logging
import uuid
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import connections
from django.db.utils import DatabaseError, ProgrammingError

logger = logging.getLogger(__name__)


def _dict_rows(cursor) -> list[dict[str, Any]]:
    cols = [c[0] for c in cursor.description]
    return [dict(zip(cols, row, strict=False)) for row in cursor.fetchall()]


def _jsonable_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in row.items():
        if isinstance(v, Decimal):
            out[k] = float(v)
        elif isinstance(v, uuid.UUID):
            out[k] = str(v)
        elif v is not None and hasattr(v, "isoformat"):
            out[k] = v.isoformat() if hasattr(v, "hour") else str(v)
        else:
            out[k] = v
    return out


def _fetch_cloud_provider_vms(cursor, cliente_id: int) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, nome, provider_id, status, criado_em, virtual_machine_id
        FROM cloud_vm
        WHERE cliente_id = %s
        ORDER BY criado_em DESC
        LIMIT 50
        """,
        [cliente_id],
    )
    rows = _dict_rows(cursor)
    return [
        {
            "id": r.get("id"),
            "name": r.get("nome"),
            "nome": r.get("nome"),
            "status": (r.get("status") or "").lower(),
            "provider_id": r.get("provider_id"),
            "virtual_machine_id": r.get("virtual_machine_id"),
            "source": "conversys_db.cloud_vm",
        }
        for r in rows
    ]


def _fetch_cloud_project_vms(cursor, cliente_id: int) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT cv.id, cv.nome, cv.cpu, cv.memoria, cv.disco, cv.status, cv.ip::text AS ip,
               cv.backup_ativo, cv.monitoramento_zabbix, cv.ip_fixo, cv.alta_disponibilidade,
               cv.sistema_operacional, cv.tooling_profile_id,
               cp.nome AS projeto_nome, cp.ambiente AS projeto_ambiente, cp.provider AS projeto_provider
        FROM cloud_cloudvm cv
        INNER JOIN cloud_cloudprojeto cp ON cp.id = cv.projeto_id
        WHERE cp.cliente_id = %s
        ORDER BY cv.criado_em DESC
        LIMIT 50
        """,
        [cliente_id],
    )
    rows = _dict_rows(cursor)
    out = []
    for r in rows:
        st = (r.get("status") or "").lower()
        out.append(
            {
                "id": r.get("id"),
                "name": r.get("nome"),
                "nome": r.get("nome"),
                "status": st,
                "cpu": r.get("cpu"),
                "memoria_gb": r.get("memoria"),
                "disco_gb": r.get("disco"),
                "ip": r.get("ip"),
                "projeto": r.get("projeto_nome"),
                "ambiente": r.get("projeto_ambiente"),
                "projeto_provider": r.get("projeto_provider"),
                "sistema_operacional": r.get("sistema_operacional"),
                "backup_ativo": r.get("backup_ativo"),
                "monitoramento_zabbix": r.get("monitoramento_zabbix"),
                "ip_fixo": r.get("ip_fixo"),
                "alta_disponibilidade": r.get("alta_disponibilidade"),
                "tooling_profile_id": r.get("tooling_profile_id"),
                "source": "conversys_db.cloud_cloudvm",
            }
        )
    return out


def _fetch_cloud_projetos(cursor, cliente_id: int) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, nome, provider, ambiente, status, criado_em, atualizado_em
        FROM cloud_cloudprojeto
        WHERE cliente_id = %s
        ORDER BY criado_em DESC
        LIMIT 40
        """,
        [cliente_id],
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_cloud_pricing_config(cursor, cliente_id: int) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT id, plataforma_mensal, valor_cpu_hora, valor_ram_gb_hora, valor_disco_gb_mes,
               valor_ip_fixo_mes, valor_backup_mes, valor_monitoramento_mes, markup_percent,
               criado_em, atualizado_em
        FROM cloud_cloudpricingconfig
        WHERE cliente_id = %s
        LIMIT 1
        """,
        [cliente_id],
    )
    rows = _dict_rows(cursor)
    if not rows:
        return None
    return _jsonable_row(dict(rows[0]))


def _fetch_cloud_invoices(cursor, cliente_id: int) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, total, created_at
        FROM cloud_invoice
        WHERE cliente_id = %s
        ORDER BY created_at DESC
        LIMIT 20
        """,
        [cliente_id],
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_cloud_vmusage(cursor, cliente_id: int) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT u.id, u.vm_id, u.cpu, u.ram, u.cost, u.timestamp, v.nome AS vm_nome
        FROM cloud_vmusage u
        INNER JOIN cloud_vm v ON v.id = u.vm_id
        WHERE v.cliente_id = %s
        ORDER BY u.timestamp DESC
        LIMIT 40
        """,
        [cliente_id],
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_cloud_virtualmachines_for_cliente(cursor, cliente_id: int) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT vm.id, vm.name, vm.cpu, vm.memory, vm.disk, vm.status, vm.ip_address::text AS ip_address,
               vm.provider_resource_id, vm.created_at
        FROM cloud_virtualmachine vm
        INNER JOIN cloud_vm v ON v.virtual_machine_id = vm.id
        WHERE v.cliente_id = %s
        ORDER BY vm.created_at DESC
        LIMIT 35
        """,
        [cliente_id],
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_cloud_copilot_logs(cursor, cliente_id: int, limit: int = 5) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, LEFT(prompt, 400) AS prompt_excerpt, criado_em
        FROM cloud_cloudcopilotlog
        WHERE cliente_id = %s
        ORDER BY criado_em DESC
        LIMIT %s
        """,
        [cliente_id, limit],
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_doctor_huddle_conversations(cursor, cliente_id: int, limit: int = 5) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, LEFT(pergunta, 250) AS pergunta_excerpt, LEFT(resposta, 400) AS resposta_excerpt, criado_em
        FROM cloud_doctorhuddleconversation
        WHERE cliente_id = %s
        ORDER BY criado_em DESC
        LIMIT %s
        """,
        [cliente_id, limit],
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_cloud_tooling_profiles(cursor) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, nome, tipo, LEFT(COALESCE(descricao, ''), 400) AS descricao_excerpt, ativo
        FROM cloud_cloudtoolingprofile
        WHERE ativo
        ORDER BY nome
        LIMIT 45
        """,
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_cloud_operating_systems(cursor) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, name, slug, ativo
        FROM cloud_cloudoperatingsystem
        WHERE ativo
        ORDER BY name
        LIMIT 45
        """,
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_cloud_vm_templates(cursor) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, name, LEFT(COALESCE(description, ''), 300) AS description_excerpt,
               install_docker, install_postgres, install_zabbix
        FROM cloud_vmtemplate
        ORDER BY name
        LIMIT 35
        """,
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_marketplace_saldo(cursor, cliente_id: int) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT cliente_id, credito_disponivel, criado_em, atualizado_em
        FROM "SaldoCliente"
        WHERE cliente_id = %s
        LIMIT 1
        """,
        [cliente_id],
    )
    rows = _dict_rows(cursor)
    if not rows:
        return None
    r = dict(rows[0])
    cred = r.get("credito_disponivel")
    if isinstance(cred, Decimal):
        cred = float(cred)
    return {
        "cliente_id": r.get("cliente_id"),
        "credito_disponivel": cred,
        "criado_em": str(r.get("criado_em") or ""),
        "atualizado_em": str(r.get("atualizado_em") or ""),
        "source": "conversys_db.SaldoCliente",
    }


def _fetch_marketplace_cesta(cursor, cliente_id: int) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT i.id, i.ativo, i.vigencia_inicio, i.vigencia_fim, i.virtual_machine_id,
               p.id AS produto_id, p.descricao_curta AS produto,
               LEFT(COALESCE(p.descricao_longa, ''), 1200) AS descricao_longa_excerpt,
               g.nome AS grupo_nome, s.nome AS subgrupo_nome
        FROM "MarketplaceCestaClienteItem" i
        INNER JOIN "CatalogoProdutos" p ON p.id = i.catalogo_produto_id
        INNER JOIN "GrupoCatalogoServicos" g ON g.id = p.grupo_id
        INNER JOIN "SubGrupoCatalogoServicos" s ON s.id = p.subgrupo_id
        WHERE i.cliente_id = %s
        ORDER BY i.criado_em DESC
        LIMIT 50
        """,
        [cliente_id],
    )
    return [
        {
            "id": r.get("id"),
            "ativo": r.get("ativo"),
            "produto": r.get("produto"),
            "produto_id": r.get("produto_id"),
            "descricao_longa_excerpt": r.get("descricao_longa_excerpt"),
            "grupo_nome": r.get("grupo_nome"),
            "subgrupo_nome": r.get("subgrupo_nome"),
            "vigencia_inicio": str(r.get("vigencia_inicio") or ""),
            "vigencia_fim": str(r.get("vigencia_fim") or ""),
            "virtual_machine_id": r.get("virtual_machine_id"),
            "source": "conversys_db.MarketplaceCestaClienteItem",
        }
        for r in _dict_rows(cursor)
    ]


def _fetch_marketplace_movimentacoes(cursor, cliente_id: int) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, tipo, valor, LEFT(COALESCE(descricao, ''), 500) AS descricao_excerpt,
               saldo_apos_movimento, catalogo_produto_id, criado_em
        FROM "MovimentacaoFinanceiraCliente"
        WHERE cliente_id = %s
        ORDER BY criado_em DESC
        LIMIT 40
        """,
        [cliente_id],
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_marketplace_grupos(cursor) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, nome, LEFT(COALESCE(descricao, ''), 400) AS descricao_excerpt, ordem, ativo
        FROM "GrupoCatalogoServicos"
        WHERE ativo = true
        ORDER BY ordem, nome
        LIMIT 50
        """,
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_marketplace_subgrupos(cursor) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT s.id, s.grupo_id, s.nome, LEFT(COALESCE(s.descricao, ''), 350) AS descricao_excerpt, s.ordem, s.ativo
        FROM "SubGrupoCatalogoServicos" s
        INNER JOIN "GrupoCatalogoServicos" g ON g.id = s.grupo_id
        WHERE s.ativo = true AND g.ativo = true
        ORDER BY g.ordem, s.ordem, s.nome
        LIMIT 100
        """,
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_marketplace_catalogo_produtos(cursor) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT p.id, p.descricao_curta, LEFT(COALESCE(p.descricao_longa, ''), 600) AS descricao_longa_excerpt,
               p.grupo_id, p.subgrupo_id, p.ativo, g.nome AS grupo_nome, s.nome AS subgrupo_nome
        FROM "CatalogoProdutos" p
        INNER JOIN "GrupoCatalogoServicos" g ON g.id = p.grupo_id
        INNER JOIN "SubGrupoCatalogoServicos" s ON s.id = p.subgrupo_id
        WHERE p.ativo = true
        ORDER BY g.ordem, s.ordem, p.id
        LIMIT 120
        """,
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_marketplace_precos(cursor) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT pr.id, pr.catalogo_produto_id, pr.valor, pr.vigencia_inicio, pr.vigencia_fim, pr.periodo, pr.criado_em
        FROM "PrecoCatalogoProduto" pr
        ORDER BY pr.catalogo_produto_id, pr.vigencia_inicio DESC
        LIMIT 180
        """,
    )
    return [_jsonable_row(dict(r)) for r in _dict_rows(cursor)]


# Tabelas sincronizadas via API Morpheus (historico_clientes_backend/cloud).
# (db_table, limit, coluna opcional de filtro por cliente)
MORPHEUS_RAG_TABLE_SPECS: tuple[tuple[str, int, str | None], ...] = (
    ("cloud_instance_type", 80, None),
    ("cloud_instance_type_layout", 120, None),
    ("cloud_morpheus_group", 100, None),
    ("cloud_morpheus_zone", 100, None),
    ("cloud_morpheus_network", 100, None),
    ("cloud_morpheus_environment", 100, None),
    ("cloud_morpheus_service_plan", 100, None),
    ("cloud_morpheus_virtual_image", 100, None),
    ("cloud_morpheus_account", 80, None),
    ("cloud_morpheus_account_available_role", 80, None),
    ("cloud_morpheus_instance", 80, None),
    ("cloud_morpheus_activity", 60, None),
    ("cloud_morpheus_monitoring_alert", 80, None),
    ("cloud_morpheus_provision_type", 80, None),
    ("cloud_morpheus_provisioning_settings", 10, "cliente_id"),
)
_MORPHEUS_RAG_TABLE_NAMES = frozenset(spec[0] for spec in MORPHEUS_RAG_TABLE_SPECS)


def _sanitize_morpheus_row(row: dict[str, Any]) -> dict[str, Any]:
    out = _jsonable_row(row)
    out.pop("raw_payload", None)
    for key, value in list(out.items()):
        if isinstance(value, str) and len(value) > 1500:
            out[key] = value[:1500] + "…"
    return out


def _fetch_morpheus_table(
    cursor,
    table_name: str,
    limit: int,
    *,
    cliente_id: int | None = None,
    cliente_column: str | None = None,
) -> list[dict[str, Any]]:
    if table_name not in _MORPHEUS_RAG_TABLE_NAMES:
        raise ValueError(f"Tabela Morpheus nao permitida: {table_name}")

    order = (
        "occurred_at DESC NULLS LAST, id DESC"
        if table_name == "cloud_morpheus_activity"
        else "id DESC"
    )
    if cliente_column and cliente_id is not None:
        cursor.execute(
            f"SELECT * FROM {table_name} WHERE {cliente_column} = %s ORDER BY {order} LIMIT %s",
            [cliente_id, limit],
        )
    else:
        cursor.execute(f"SELECT * FROM {table_name} ORDER BY {order} LIMIT %s", [limit])
    return [_sanitize_morpheus_row(dict(r)) for r in _dict_rows(cursor)]


def _fetch_morpheus_tables_for_rag(cursor, cliente_id: int) -> dict[str, Any]:
    tables: dict[str, Any] = {}
    errors: list[str] = []
    for table_name, limit, cliente_col in MORPHEUS_RAG_TABLE_SPECS:
        try:
            tables[table_name] = _fetch_morpheus_table(
                cursor,
                table_name,
                limit,
                cliente_id=cliente_id,
                cliente_column=cliente_col,
            )
        except (ProgrammingError, DatabaseError) as exc:
            errors.append(f"{table_name}: {exc}")
            tables[table_name] = []
    return {"tables": tables, "errors": errors}


def fetch_conversys_monolith_snapshot(cliente_id: int, module: str) -> dict[str, Any]:
    """Retorna fragmentos de contexto a partir do banco do monólito."""
    out: dict[str, Any] = {
        "cliente_id": cliente_id,
        "module": module,
        "source": "conversys_monolith_postgres",
        "conversys_apps_configured": "conversys_apps" in settings.DATABASES,
        "cloud_tables": {},
        "marketplace_tables": {},
        "morpheus_tables": {},
    }
    if "conversys_apps" not in settings.DATABASES:
        out["note"] = (
            "conversys_apps nao configurado no Django (.env: CONVERSYS_APPS_DATABASE_URL ou "
            "SYNC_SOURCE_DATABASE_URL apontando para o Postgres do historico_clientes_backend)."
        )
        return out

    try:
        conn = connections["conversys_apps"]
    except KeyError:
        out["conversys_apps_configured"] = False
        out["note"] = "conversys_apps connection missing"
        return out

    errors: list[str] = []
    cloud_tables: dict[str, Any] = {}
    marketplace_tables: dict[str, Any] = {}

    with conn.cursor() as cursor:
        if module in ("cloud", "both"):
            for label, fn in (
                ("cloud_vm", lambda: _fetch_cloud_provider_vms(cursor, cliente_id)),
                ("cloud_cloudvm", lambda: _fetch_cloud_project_vms(cursor, cliente_id)),
                ("cloud_cloudprojeto", lambda: _fetch_cloud_projetos(cursor, cliente_id)),
                ("cloud_cloudpricingconfig", lambda: _fetch_cloud_pricing_config(cursor, cliente_id)),
                ("cloud_invoice", lambda: _fetch_cloud_invoices(cursor, cliente_id)),
                ("cloud_vmusage", lambda: _fetch_cloud_vmusage(cursor, cliente_id)),
                ("cloud_virtualmachine", lambda: _fetch_cloud_virtualmachines_for_cliente(cursor, cliente_id)),
                ("cloud_cloudcopilotlog", lambda: _fetch_cloud_copilot_logs(cursor, cliente_id)),
                ("cloud_doctorhuddleconversation", lambda: _fetch_doctor_huddle_conversations(cursor, cliente_id)),
                ("cloud_cloudtoolingprofile", lambda: _fetch_cloud_tooling_profiles(cursor)),
                ("cloud_cloudoperatingsystem", lambda: _fetch_cloud_operating_systems(cursor)),
                ("cloud_vmtemplate", lambda: _fetch_cloud_vm_templates(cursor)),
            ):
                try:
                    cloud_tables[label] = fn()
                except (ProgrammingError, DatabaseError) as e:
                    errors.append(f"{label}: {e}")
                    cloud_tables[label] = [] if label != "cloud_cloudpricingconfig" else None

            morpheus = _fetch_morpheus_tables_for_rag(cursor, cliente_id)
            out["morpheus_tables"] = morpheus["tables"]
            errors.extend(morpheus["errors"])

        if module in ("marketplace", "both"):
            for label, fn in (
                ("SaldoCliente", lambda: _fetch_marketplace_saldo(cursor, cliente_id)),
                ("MarketplaceCestaClienteItem", lambda: _fetch_marketplace_cesta(cursor, cliente_id)),
                ("MovimentacaoFinanceiraCliente", lambda: _fetch_marketplace_movimentacoes(cursor, cliente_id)),
                ("GrupoCatalogoServicos", lambda: _fetch_marketplace_grupos(cursor)),
                ("SubGrupoCatalogoServicos", lambda: _fetch_marketplace_subgrupos(cursor)),
                ("CatalogoProdutos", lambda: _fetch_marketplace_catalogo_produtos(cursor)),
                ("PrecoCatalogoProduto", lambda: _fetch_marketplace_precos(cursor)),
            ):
                try:
                    marketplace_tables[label] = fn()
                except (ProgrammingError, DatabaseError) as e:
                    errors.append(f"{label}: {e}")
                    marketplace_tables[label] = [] if label != "SaldoCliente" else None

    out["cloud_tables"] = cloud_tables
    out["marketplace_tables"] = marketplace_tables

    vms_pv = cloud_tables.get("cloud_vm") or []
    vms_proj = cloud_tables.get("cloud_cloudvm") or []
    out["conversys_cloud_provider_vms"] = vms_pv
    out["conversys_cloud_project_vms"] = vms_proj

    saldo = marketplace_tables.get("SaldoCliente")
    out["conversys_marketplace_saldo"] = saldo
    out["conversys_marketplace_cesta"] = list(marketplace_tables.get("MarketplaceCestaClienteItem") or [])

    if errors:
        out["conversys_db_errors"] = errors
        logger.warning("conversys_monolith_queries_partial_failure cliente=%s errors=%s", cliente_id, errors)

    return out


def merge_conversys_monolith_into_context(
    context: dict[str, Any],
    cliente_id: int,
    module: str,
) -> dict[str, Any]:
    """
    Injeta dados do monólito e preenche chaves usadas por _rule_based_reply / LLM quando ainda vazias.

    - `vms`: união cloud_vm + cloud_cloudvm
    - `marketplace_saldo`, `marketplace_cesta`: se API não preencheu
    """
    snap = fetch_conversys_monolith_snapshot(cliente_id, module)
    merged = {**context, "conversys_monolith": snap}

    if module in ("cloud", "both"):
        combined: list[dict[str, Any]] = []
        combined.extend(snap.get("conversys_cloud_provider_vms") or [])
        combined.extend(snap.get("conversys_cloud_project_vms") or [])
        if combined:
            merged.setdefault("conversys_db_cloud_vms_combined", combined)
            if not merged.get("vms"):
                merged["vms"] = combined

    if module in ("marketplace", "both"):
        if "marketplace_cesta" not in merged:
            merged["marketplace_cesta"] = list(snap.get("conversys_marketplace_cesta") or [])
        elif merged.get("marketplace_cesta") is None:
            merged["marketplace_cesta"] = list(snap.get("conversys_marketplace_cesta") or [])

        if "marketplace_saldo" not in merged or merged.get("marketplace_saldo") is None:
            if snap.get("conversys_apps_configured") is False:
                merged["marketplace_saldo"] = {
                    "credito_disponivel": None,
                    "note": (
                        "Banco monólito (conversys_apps) nao configurado no .env do copilot; "
                        "defina CONVERSYS_APPS_DATABASE_URL ou SYNC_SOURCE_DATABASE_URL."
                    ),
                }
            else:
                saldo = snap.get("conversys_marketplace_saldo")
                if saldo and isinstance(saldo, dict) and "credito_disponivel" in saldo:
                    merged["marketplace_saldo"] = saldo
                else:
                    merged["marketplace_saldo"] = {
                        "credito_disponivel": None,
                        "note": "Nenhum registro em SaldoCliente para este cliente_id no banco monólito.",
                    }

    return merged
