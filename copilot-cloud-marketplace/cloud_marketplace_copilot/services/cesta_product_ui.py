"""UI de aquisição de produtos (botões) para respostas do chat Django."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any


def _product_label(prod: dict[str, Any]) -> str:
    return (prod.get("descricao_curta") or prod.get("produto") or "").strip()


def _product_id(prod: dict[str, Any]) -> int | None:
    raw = prod.get("id") or prod.get("produto_id") or prod.get("catalogo_produto_id")
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def get_catalog_products(context: dict[str, Any]) -> list[dict[str, Any]]:
    cat = context.get("marketplace_catalogo")
    if isinstance(cat, list):
        return [x for x in cat if isinstance(x, dict)]
    mono = context.get("conversys_monolith") or {}
    tables = mono.get("marketplace_tables") or {}
    if isinstance(tables, dict):
        raw = tables.get("CatalogoProdutos")
        if isinstance(raw, list):
            return [x for x in raw if isinstance(x, dict)]
    return []


def get_cesta_items(context: dict[str, Any]) -> list[dict[str, Any]]:
    cesta = context.get("marketplace_cesta")
    if isinstance(cesta, list):
        return [x for x in cesta if isinstance(x, dict)]
    mono = context.get("conversys_monolith") or {}
    raw = mono.get("conversys_marketplace_cesta")
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    return []


def _name_in_reply(name: str, reply_low: str) -> bool:
    n = (name or "").strip().lower()
    if not n or len(n) < 4:
        return False
    if n in reply_low:
        return True
    parts = [p for p in re.split(r"[\s\-–—]+", n) if len(p) >= 5]
    return any(p in reply_low for p in parts)


def build_product_acquire_ui(
    reply: str,
    context: dict[str, Any],
    *,
    cliente_id: int,
    max_products: int = 6,
) -> dict[str, Any] | None:
    catalog = get_catalog_products(context)
    if not catalog:
        return None

    cesta = get_cesta_items(context)
    cesta_qty: Counter[int] = Counter()
    for it in cesta:
        if it.get("ativo") in (True, "true", "t", 1, "1"):
            pid = _product_id(it) or _product_id(
                {"id": it.get("catalogo_produto_id")}
            )
            if pid is not None:
                cesta_qty[pid] += 1

    reply_low = (reply or "").lower()
    seen_ids: set[int] = set()
    products: list[dict[str, Any]] = []

    for prod in catalog:
        pid = _product_id(prod)
        label = _product_label(prod)
        if pid is None or not label or pid in seen_ids:
            continue
        if not _name_in_reply(label, reply_low):
            continue
        seen_ids.add(pid)
        products.append(
            {
                "catalogo_produto_id": pid,
                "label": label,
                "grupo_nome": prod.get("grupo_nome") or "",
                "subgrupo_nome": prod.get("subgrupo_nome") or "",
                "already_in_cesta": cesta_qty.get(pid, 0) > 0,
                "cesta_quantity": cesta_qty.get(pid, 0),
            }
        )
        if len(products) >= max_products:
            break

    if not products:
        keywords = (
            "kubernetes", "k8s", "gpu", "nvme", "cluster", "vm", "backup",
            "monitor", "zabbix", "storage", "ia", "ai",
        )
        for prod in catalog:
            pid = _product_id(prod)
            label = _product_label(prod)
            if pid is None or not label or pid in seen_ids:
                continue
            blob = f"{label} {prod.get('grupo_nome') or ''} {prod.get('subgrupo_nome') or ''}".lower()
            if not any(k in reply_low or k in blob for k in keywords if k in reply_low):
                continue
            seen_ids.add(pid)
            products.append(
                {
                    "catalogo_produto_id": pid,
                    "label": label,
                    "grupo_nome": prod.get("grupo_nome") or "",
                    "subgrupo_nome": prod.get("subgrupo_nome") or "",
                    "already_in_cesta": cesta_qty.get(pid, 0) > 0,
                    "cesta_quantity": cesta_qty.get(pid, 0),
                }
            )
            if len(products) >= max_products:
                break

    if not products:
        return None

    return {
        "show_acquire_buttons": True,
        "cliente_id": int(cliente_id),
        "products": products[:max_products],
    }
