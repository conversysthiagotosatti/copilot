"""Cliente HTTP para o microserviço cloud-copilot-service (RAG / mesmo contexto FastAPI)."""

from __future__ import annotations

import logging
import time
from typing import Any
from uuid import UUID

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)


def _service_jwt() -> str | None:
    secret = getattr(settings, "CLOUD_COPILOT_JWT_HS256_SECRET", "") or ""
    if not secret.strip():
        return None
    tid = getattr(settings, "CLOUD_COPILOT_TENANT_ID", "") or ""
    if not tid.strip():
        return None
    try:
        tid_norm = str(UUID(tid.strip()))
    except ValueError:
        return None
    try:
        import jwt
    except ImportError:
        logger.warning("cloud_copilot_jwt: PyJWT nao disponivel")
        return None

    uid = getattr(settings, "CLOUD_COPILOT_SERVICE_USER_ID", "django-copilot") or "django-copilot"
    payload: dict[str, Any] = {
        "tenant_id": tid_norm,
        "user_id": uid,
        "roles": ["admin"],
        "permissions": ["rag:read", "rag:write", "chat:write", "tenant:admin"],
        "exp": int(time.time()) + 3600,
    }
    token = jwt.encode(payload, secret, algorithm="HS256")
    if isinstance(token, bytes):
        return token.decode("ascii")
    return str(token)


def fetch_fastapi_rag_context(
    user_query: str,
    *,
    context_hints: str | None = None,
    multi_query: bool = True,
    cliente_id: int | None = None,
) -> dict[str, Any] | None:
    """
    Chama POST /api/v1/rag/query no cloud-copilot-service (mesmo fluxo de contexto RAG do FastAPI).

    `context_hints`: texto derivado do snapshot (cliente, VMs, catalogo) para melhorar recall.
    `multi_query`: quando True e ha hints, o servico faz duas buscas e funde por melhor score.

    Retorna dict serializavel para injetar em context['fastapi_rag'] ou None se desabilitado / erro.
    """
    base = (getattr(settings, "CLOUD_COPILOT_API_BASE_URL", "") or "").strip().rstrip("/")
    if not base:
        return None
    if not getattr(settings, "CLOUD_COPILOT_RAG_ENABLED", True):
        return None

    token = _service_jwt()
    if not token:
        logger.debug("cloud_copilot_rag: sem JWT (configure CLOUD_COPILOT_JWT_HS256_SECRET e TENANT_ID)")
        return None

    try:
        tid = str(UUID(str(getattr(settings, "CLOUD_COPILOT_TENANT_ID", "").strip())))
    except ValueError:
        logger.debug("cloud_copilot_rag: CLOUD_COPILOT_TENANT_ID invalido")
        return None
    url = f"{base}/api/v1/rag/query"
    body: dict[str, Any] = {
        "tenant_id": tid,
        "query": user_query.strip(),
        "top_k": int(getattr(settings, "CLOUD_COPILOT_RAG_TOP_K", 8)),
        "collection": getattr(settings, "CLOUD_COPILOT_RAG_COLLECTION", None) or None,
        "multi_query": bool(multi_query),
    }
    ch = (context_hints or "").strip()
    if ch:
        body["context_hints"] = ch[:8000]
    if cliente_id:
        from cloud_marketplace_copilot.services.openai_key import resolve_openai_api_key

        api_key = resolve_openai_api_key(cliente_id)
        if api_key:
            body["openai_api_key"] = api_key
    try:
        with httpx.Client(timeout=float(getattr(settings, "CLOUD_COPILOT_HTTP_TIMEOUT", 20.0))) as client:
            r = client.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
        if r.status_code >= 400:
            logger.warning("cloud_copilot_rag_http_%s: %s", r.status_code, r.text[:500])
            return {"error": f"http_{r.status_code}", "chunks": [], "sufficient": False}
        data = r.json()
        chunks = data.get("chunks") or []
        out: list[dict[str, Any]] = []
        for c in chunks:
            if isinstance(c, dict):
                out.append(
                    {
                        "id": c.get("id"),
                        "score": c.get("score"),
                        "text": (c.get("text") or "")[:5000],
                        "metadata": c.get("metadata") or {},
                    }
                )
        return {
            "source": "cloud_copilot_service",
            "endpoint": "/api/v1/rag/query",
            "chunks": out,
            "sufficient": bool(data.get("sufficient")),
            "vector_backend": data.get("vector_backend"),
        }
    except Exception as exc:
        logger.warning("cloud_copilot_rag_error: %s", exc)
        return {"error": str(exc), "chunks": [], "sufficient": False}


def merge_fastapi_rag_into_context(
    context: dict[str, Any],
    user_message: str,
    *,
    intent: str | None = None,
    module: str | None = None,
) -> dict[str, Any]:
    """Acrescenta ao snapshot de contexto o mesmo RAG usado pelo FastAPI."""
    from cloud_marketplace_copilot.services.rag_retrieval_hints import build_rag_retrieval_hints

    mod = module if module is not None else str(context.get("module") or "both")
    inte = intent if intent is not None else "general"
    hints: str | None = None
    if getattr(settings, "CLOUD_COPILOT_RAG_CONTEXT_HINTS_ENABLED", True):
        max_h = int(getattr(settings, "CLOUD_COPILOT_RAG_HINTS_MAX_CHARS", 6000))
        built = build_rag_retrieval_hints(context, intent=inte, module=mod, max_chars=max_h).strip()
        hints = built or None
    mq = bool(getattr(settings, "CLOUD_COPILOT_RAG_MULTI_QUERY", True))
    cliente_id = context.get("cliente_id")
    try:
        cid = int(cliente_id) if cliente_id is not None else None
    except (TypeError, ValueError):
        cid = None
    rag = fetch_fastapi_rag_context(
        user_message,
        context_hints=hints,
        multi_query=mq,
        cliente_id=cid,
    )
    if rag is not None:
        context = {**context, "fastapi_rag": rag}
    return context
