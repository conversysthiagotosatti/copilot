"""Respostas e blocos de prompt para cesta e catálogo do marketplace (dados estruturados)."""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any


_CHUNK_CITE_RE = re.compile(
    r"\[Chunk\s*\d+(?:\s*[,;]\s*Chunk\s*\d+)*\]",
    re.IGNORECASE,
)
_CHUNK_WORD_RE = re.compile(r"\b(?:conforme|no|do)\s+contexto\s+\[Chunk\s*\d+\]", re.IGNORECASE)

_CESTA_QUERY_RE = re.compile(
    r"\b(cesta|carrinho|produtos?\s+(da|na|de)\s+cesta|itens?\s+(da|na)\s+cesta|"
    r"o\s+que\s+tenho\s+contratado|servi[cç]os?\s+contratados?)\b",
    re.IGNORECASE,
)


def is_cesta_query(text: str) -> bool:
    return bool(_CESTA_QUERY_RE.search(text or ""))


def sanitize_user_reply(text: str) -> str:
    """Remove referências a chunks na resposta exibida ao usuário."""
    if not text:
        return text
    out = _CHUNK_CITE_RE.sub("", text)
    out = _CHUNK_WORD_RE.sub("", out)
    out = re.sub(
        r",?\s*conforme\s+(?:mencionado\s+)?(?:no\s+)?contexto\.?",
        "",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r" \.", ".", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def get_catalog_products(structured: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not structured:
        return []
    cat = structured.get("marketplace_catalogo")
    if isinstance(cat, list):
        return [x for x in cat if isinstance(x, dict)]
    mono = structured.get("conversys_monolith")
    if isinstance(mono, dict):
        tables = mono.get("marketplace_tables") or {}
        if isinstance(tables, dict):
            raw = tables.get("CatalogoProdutos")
            if isinstance(raw, list):
                return [x for x in raw if isinstance(x, dict)]
    return []


def has_marketplace_product_data(structured: dict[str, Any] | None) -> bool:
    return bool(get_cesta_items(structured)) or bool(get_catalog_products(structured))


def get_cesta_items(structured: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not structured:
        return []
    cesta = structured.get("marketplace_cesta")
    if isinstance(cesta, list):
        return [x for x in cesta if isinstance(x, dict)]
    mono = structured.get("conversys_monolith")
    if isinstance(mono, dict):
        tables = mono.get("marketplace_tables") or {}
        if isinstance(tables, dict):
            raw = tables.get("MarketplaceCestaClienteItem")
            if isinstance(raw, list):
                return [x for x in raw if isinstance(x, dict)]
    return []


def format_cesta_rag_block(cesta: list[dict[str, Any]], *, cliente_id: int | None = None) -> str:
    """Texto injetado em RAG_CONTEXT quando a pergunta e sobre cesta."""
    lines = [
        "## Cesta do cliente (dados estruturados — MarketplaceCestaClienteItem)",
        "",
    ]
    if cliente_id is not None:
        lines.append(f"Cliente ID: {cliente_id}")
        lines.append("")
    if not cesta:
        lines.append("Nenhum item na cesta nos dados lidos.")
        return "\n".join(lines)
    lines.append(f"Total de itens: {len(cesta)}")
    lines.append("")
    for i, it in enumerate(cesta, 1):
        prod = (it.get("produto") or it.get("descricao_curta") or "—").strip()
        ativo = it.get("ativo")
        grupo = it.get("grupo_nome") or ""
        sub = it.get("subgrupo_nome") or ""
        vig = ""
        if it.get("vigencia_inicio") or it.get("vigencia_fim"):
            vig = f" | vigencia {it.get('vigencia_inicio')} — {it.get('vigencia_fim')}"
        lines.append(f"### Item {i}: {prod}")
        lines.append(f"- ativo: {ativo} | grupo: {grupo} | subgrupo: {sub}{vig}")
        excerpt = (it.get("descricao_longa_excerpt") or "").strip()
        if excerpt:
            lines.append(f"- descricao: {excerpt[:500]}")
        lines.append("")
    return "\n".join(lines).strip()


def format_catalog_rag_block(catalog: list[dict[str, Any]]) -> str:
    lines = [
        "## Catálogo de produtos cadastrados (CatalogoProdutos — ativos)",
        "",
    ]
    if not catalog:
        lines.append("Nenhum produto ativo no catálogo nos dados lidos.")
        return "\n".join(lines)
    lines.append(f"Total no catálogo (amostra): {len(catalog)}")
    lines.append("")
    for i, it in enumerate(catalog[:40], 1):
        prod = (it.get("descricao_curta") or it.get("produto") or "—").strip()
        grupo = it.get("grupo_nome") or ""
        sub = it.get("subgrupo_nome") or ""
        ativo = it.get("ativo")
        lines.append(f"### Catálogo {i}: {prod}")
        lines.append(f"- ativo: {ativo} | grupo: {grupo} | subgrupo: {sub}")
        excerpt = (it.get("descricao_longa_excerpt") or "").strip()
        if excerpt:
            lines.append(f"- descricao: {excerpt[:400]}")
        lines.append("")
    return "\n".join(lines).strip()


def format_marketplace_products_block(
    structured: dict[str, Any] | None,
    *,
    cliente_id: int | None = None,
) -> str:
    """Bloco unificado (cesta + catálogo) para RAG/RUNTIME — sugestões de produtos."""
    cesta = get_cesta_items(structured)
    catalog = get_catalog_products(structured)
    if not cesta and not catalog:
        return ""
    parts = [
        "## Produtos marketplace (use para sugerir soluções ao pedido do usuário)",
        "Relacione cada necessidade técnica a produtos listados abaixo (nome, grupo, ativo).",
        "",
    ]
    if cesta:
        parts.append(format_cesta_rag_block(cesta, cliente_id=cliente_id))
        parts.append("")
    if catalog:
        parts.append(format_catalog_rag_block(catalog))
    return "\n".join(parts).strip()


def merge_products_into_rag_context(
    rag_context: str,
    structured: dict[str, Any] | None,
    *,
    cliente_id: int | None = None,
) -> str:
    block = format_marketplace_products_block(structured, cliente_id=cliente_id)
    if not block:
        return rag_context
    if block in (rag_context or ""):
        return rag_context
    base = (rag_context or "").strip()
    return f"{block}\n\n{base}".strip() if base else block


def format_cesta_structured_json(cesta: list[dict[str, Any]]) -> str:
    return json.dumps(cesta, ensure_ascii=False, indent=2)


def reply_from_cesta(cesta: list[dict[str, Any]], *, cliente_id: int | None = None) -> str:
    """Resposta deterministica quando o RAG nao retornou chunks mas a cesta existe."""
    if not cesta:
        who = f" (cliente {cliente_id})" if cliente_id else ""
        return (
            f"Não há itens na sua cesta{who} nos dados do marketplace consultados agora. "
            "Se você acabou de contratar um produto, aguarde a sincronização ou confirme o cliente_id."
        )
    header = "Produtos na sua cesta:"
    if cliente_id is not None:
        header = f"Produtos na sua cesta (cliente {cliente_id}):"
    lines = [header, ""]
    for it in cesta:
        prod = (it.get("produto") or "—").strip()
        ativo = it.get("ativo")
        flag = "ativo" if ativo in (True, "true", "t", 1, "1") else "inativo"
        extra = []
        if it.get("grupo_nome"):
            extra.append(str(it["grupo_nome"]))
        if it.get("subgrupo_nome"):
            extra.append(str(it["subgrupo_nome"]))
        suffix = f" ({', '.join(extra)})" if extra else ""
        lines.append(f"- {prod} — {flag}{suffix}")
    return "\n".join(lines)


def _product_label(prod: dict[str, Any]) -> str:
    return (prod.get("descricao_curta") or prod.get("produto") or "").strip()


def _product_id(prod: dict[str, Any]) -> int | None:
    raw = prod.get("id") or prod.get("produto_id") or prod.get("catalogo_produto_id")
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _normalize_match_text(text: str) -> str:
    import unicodedata

    t = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _extract_numbered_product_titles(reply: str) -> list[str]:
    """Extrai títulos de listas numeradas (ex.: '1. **VM média (4 vCPU)**')."""
    titles: list[str] = []
    for m in re.finditer(
        r"(?m)^\s*\d+\.\s*\*?\*?\s*([^:\n]+?)(?:\s*\(|:|\*\*|$)",
        reply or "",
    ):
        title = (m.group(1) or "").strip().strip("*").strip()
        if len(title) >= 4:
            titles.append(title)
    return titles


def _name_in_reply(name: str, reply_low: str, *, reply_norm: str | None = None) -> bool:
    n = (name or "").strip().lower()
    if not n or len(n) < 4:
        return False
    norm_reply = reply_norm if reply_norm is not None else _normalize_match_text(reply_low)
    norm_name = _normalize_match_text(n)
    if norm_name in norm_reply or n in reply_low:
        return True
    for title in _extract_numbered_product_titles(reply_low):
        tnorm = _normalize_match_text(title)
        if norm_name in tnorm or tnorm in norm_name:
            return True
        if norm_name[:12] in tnorm or tnorm[:12] in norm_name:
            return True
    parts = [p for p in re.split(r"[\s\-–—]+", norm_name) if len(p) >= 5]
    return any(p in norm_reply for p in parts)


def build_product_acquire_ui(
    reply: str,
    structured: dict[str, Any] | None,
    *,
    cliente_id: int | None,
    max_products: int = 6,
) -> dict[str, Any] | None:
    """Botões de aquisição: produtos do catálogo mencionados na resposta (ou sugeridos)."""
    if not structured or cliente_id is None:
        return None
    catalog = get_catalog_products(structured)
    if not catalog:
        return None

    cesta = get_cesta_items(structured)
    cesta_qty: Counter[int] = Counter()
    for it in cesta:
        if it.get("ativo") in (True, "true", "t", 1, "1"):
            pid = _product_id(it) or _product_id(
                {"id": it.get("catalogo_produto_id")}
            )
            if pid is not None:
                cesta_qty[pid] += 1

    reply_low = (reply or "").lower()
    reply_norm = _normalize_match_text(reply_low)
    seen_ids: set[int] = set()
    products: list[dict[str, Any]] = []

    for prod in catalog:
        pid = _product_id(prod)
        label = _product_label(prod)
        if pid is None or not label or pid in seen_ids:
            continue
        if not _name_in_reply(label, reply_low, reply_norm=reply_norm):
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

    if len(products) < 1:
        keywords = (
            "kubernetes", "k8s", "gpu", "nvme", "cluster", "vm", "backup",
            "monitor", "zabbix", "storage", "ia", "ai", "machine learning",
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


def build_retrieval_hints_from_structured(structured: dict[str, Any]) -> str:
    """Hints para melhorar busca RAG (cesta + catalogo)."""
    lines: list[str] = []
    cesta = get_cesta_items(structured)
    if cesta:
        prods = [
            str(it.get("produto") or it.get("descricao_curta")).strip()
            for it in cesta[:20]
            if it.get("produto") or it.get("descricao_curta")
        ]
        if prods:
            lines.append("cesta_produtos: " + ", ".join(prods))
    catalog = get_catalog_products(structured)
    if catalog:
        labs = [
            str(it.get("descricao_curta") or it.get("produto")).strip()
            for it in catalog[:24]
            if it.get("descricao_curta") or it.get("produto")
        ]
        if labs:
            lines.append("catalogo_produtos: " + ", ".join(labs))
    saldo = structured.get("marketplace_saldo")
    if isinstance(saldo, dict) and saldo.get("credito_disponivel") is not None:
        lines.append(f"saldo_credito={saldo.get('credito_disponivel')}")
    return "\n".join(lines)
