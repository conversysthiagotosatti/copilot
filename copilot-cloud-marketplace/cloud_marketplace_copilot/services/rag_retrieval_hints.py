"""Texto auxiliar para enriquecer a consulta RAG (recall) a partir do snapshot de contexto."""

from __future__ import annotations

from typing import Any


def _vm_label(vm: dict[str, Any]) -> str | None:
    name = vm.get("name") or vm.get("nome") or vm.get("hostname")
    if not name:
        return None
    bits = [str(name)]
    if vm.get("projeto"):
        bits.append(f"projeto={vm['projeto']}")
    if vm.get("status"):
        bits.append(f"status={vm['status']}")
    return " ".join(bits)


def _catalog_labels(rows: Any, limit: int) -> list[str]:
    if not isinstance(rows, list):
        return []
    out: list[str] = []
    for row in rows[:limit]:
        if not isinstance(row, dict):
            continue
        label = (
            row.get("descricao_curta")
            or row.get("descricao")
            or row.get("nome")
            or row.get("titulo")
            or row.get("produto")
        )
        if label:
            out.append(str(label).strip())
    return out


def build_rag_retrieval_hints(
    context: dict[str, Any],
    *,
    intent: str,
    module: str,
    max_chars: int = 6000,
) -> str:
    """Resume dados ja carregados para orientar embeddings / segunda passada no vector store."""
    lines: list[str] = [
        f"modulo_copilot={module}",
        f"intencao_detectada={intent}",
    ]

    cid = context.get("cliente_id")
    if cid is not None:
        lines.append(f"cliente_id={cid}")

    cli = context.get("cliente")
    if isinstance(cli, dict) and cli.get("nome"):
        lines.append(f"cliente_nome={cli.get('nome')}")

    mono = context.get("conversys_monolith")
    if isinstance(mono, dict):
        if mono.get("conversys_apps_configured") is not None:
            lines.append(f"monolitho_sql_configurado={mono.get('conversys_apps_configured')}")
        if mono.get("note"):
            lines.append(f"monolitho: {mono['note'][:400]}")
        ctables = mono.get("cloud_tables") or {}
        if isinstance(ctables, dict):
            pr = ctables.get("cloud_cloudprojeto")
            if isinstance(pr, list):
                names = [p.get("nome") for p in pr[:10] if isinstance(p, dict) and p.get("nome")]
                if names:
                    lines.append("projetos_cloud: " + ", ".join(str(n) for n in names))
        mtables = mono.get("marketplace_tables") or {}
        if isinstance(mtables, dict):
            cat = mtables.get("CatalogoProdutos")
            labs = _catalog_labels(cat, 22)
            if labs:
                lines.append("catalogo_monolith: " + ", ".join(labs))

    vms = context.get("vms")
    if isinstance(vms, list) and vms:
        labels = []
        for vm in vms[:14]:
            if isinstance(vm, dict):
                lab = _vm_label(vm)
                if lab:
                    labels.append(lab)
        if labels:
            lines.append("vms: " + "; ".join(labels))

    saldo = context.get("marketplace_saldo")
    if isinstance(saldo, dict) and saldo.get("credito_disponivel") is not None:
        lines.append(f"saldo_credito={saldo.get('credito_disponivel')}")
        if saldo.get("note"):
            lines.append(f"saldo_note: {str(saldo['note'])[:200]}")

    cesta = context.get("marketplace_cesta")
    if isinstance(cesta, list) and cesta:
        prods: list[str] = []
        for it in cesta[:16]:
            if isinstance(it, dict) and it.get("produto"):
                prods.append(str(it["produto"]).strip())
        if prods:
            lines.append("cesta_produtos: " + ", ".join(prods))

    for key, label, lim in (
        ("marketplace_catalogo", "catalogo", 18),
        ("marketplace_grupos", "grupos", 12),
    ):
        chunk = context.get(key)
        labs = _catalog_labels(chunk, lim)
        if labs:
            lines.append(f"{label}: " + ", ".join(labs))

    params = context.get("parametros_cliente")
    if isinstance(params, list) and params:
        nomes = []
        for p in params[:35]:
            if isinstance(p, dict) and p.get("nome"):
                nomes.append(str(p["nome"]).strip())
        if nomes:
            lines.append("parametros_nomes: " + ", ".join(nomes))

    text = "\n".join(lines).strip()
    if len(text) > max_chars:
        return text[: max_chars - 20] + "\n...(truncado)"
    return text
