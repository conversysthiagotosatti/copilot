"""Consulta chunks RAG no cloud-copilot para o painel admin."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx
from django.conf import settings

from cloud_marketplace_copilot.services.cloud_copilot_client import _service_jwt
from cloud_marketplace_copilot.services.openai_key import (
    first_cliente_id_with_openai_key,
    resolve_openai_api_key,
)


def explore_rag(
    *,
    query: str = "",
    collection: str | None = None,
    document_id: str | None = None,
    cliente_id: int | None = None,
    modulo: str = "both",
    top_k: int = 32,
) -> dict[str, Any]:
    base = (getattr(settings, "CLOUD_COPILOT_API_BASE_URL", "") or "").strip().rstrip("/")
    if not base:
        return {"error": "CLOUD_COPILOT_API_BASE_URL nao configurado.", "chunks": []}

    token = _service_jwt()
    if not token:
        return {"error": "JWT cloud-copilot indisponivel.", "chunks": []}

    try:
        tenant_id = str(UUID(str(getattr(settings, "CLOUD_COPILOT_TENANT_ID", "").strip())))
    except ValueError:
        return {"error": "CLOUD_COPILOT_TENANT_ID invalido.", "chunks": []}

    cid = cliente_id
    if cid is None:
        raw = (getattr(settings, "CLOUD_COPILOT_DEFAULT_CLIENTE_ID", "") or "").strip()
        if raw.isdigit():
            cid = int(raw)
    if cid is None:
        cid = first_cliente_id_with_openai_key()

    api_key = resolve_openai_api_key(cid) if cid else ""
    if not api_key:
        return {"error": "OpenAI API key nao encontrada.", "chunks": []}

    body: dict[str, Any] = {
        "tenant_id": tenant_id,
        "query": query or "*",
        "collection": collection or "",
        "top_k": top_k,
        "metadata": {"module": modulo, "tenant_id": tenant_id},
        "openai_api_key": api_key,
    }
    if document_id:
        body["document_id"] = document_id

    url = f"{base}/api/v1/rag/explore"
    try:
        with httpx.Client(timeout=90.0) as client:
            r = client.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        return {"error": f"Conexao: {exc}", "chunks": []}

    if r.status_code >= 400:
        detail = r.text[:400]
        try:
            detail = r.json().get("detail", detail)
        except Exception:
            pass
        return {"error": f"HTTP {r.status_code}: {detail}", "chunks": []}

    data = r.json()
    return {
        "chunks": data.get("chunks") or [],
        "mode": data.get("mode"),
        "collection": data.get("collection"),
        "document_id": data.get("document_id"),
        "vector_backend": data.get("vector_backend"),
        "error": None,
    }
