"""Pagina e API para acompanhar e disparar integracao JSON → Documentos RAG."""

from __future__ import annotations

import json

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from cloud_marketplace_copilot.models import CopilotModule, CopilotRagDocument
from cloud_marketplace_copilot.services.marketplace_dashboard import list_dashboard_clientes
from cloud_marketplace_copilot.services.rag_document_json import ingest_system_json_record
from cloud_marketplace_copilot.services.rag_json_integration import (
    integration_page_context,
    list_json_rag_integrations,
)
from cloud_marketplace_copilot.services.rag_marketplace_tables_sync import (
    preview_monolith_tables_for_rag,
    sync_monolith_tables_to_rag,
)
from cloud_marketplace_copilot.services.rag_reprocess import reprocess_rag_base
from cloud_marketplace_copilot.views import _parse_rag_json_ingest_body


def _default_cliente_id() -> int:
    raw = getattr(settings, "COPILOT_DEFAULT_CLIENTE_ID", 1)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 1


class CopilotRagJsonIntegrationPageView(View):
    """GET /copilot/rag-json/ — acompanhamento e formulario de integracao."""

    def get(self, request):
        try:
            cliente_id = int(request.GET.get("cliente_id") or _default_cliente_id())
        except (TypeError, ValueError):
            cliente_id = _default_cliente_id()
        modulo = (request.GET.get("modulo") or "").strip().lower()
        source_type = (request.GET.get("source_type") or "").strip().lower()
        ctx = integration_page_context(
            cliente_id=cliente_id,
            modulo=modulo or None,
            source_type=source_type or None,
        )
        ctx["clientes"] = list_dashboard_clientes()
        return render(request, "copilot/rag_json_integration.html", ctx)


class CopilotRagJsonIntegrationApiView(APIView):
    """GET lista de integracoes JSON RAG."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            cliente_id = int(request.query_params.get("cliente_id") or _default_cliente_id())
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id invalido."}, status=400)
        modulo = (request.query_params.get("modulo") or "").strip().lower() or None
        source_type = (request.query_params.get("source_type") or "").strip().lower() or None
        limit = int(request.query_params.get("limit") or 80)
        data = list_json_rag_integrations(
            cliente_id=cliente_id,
            modulo=modulo,
            source_type=source_type,
            limit=min(limit, 200),
        )
        return Response(
            {
                "cliente_id": cliente_id,
                "modulo": modulo,
                "source_type": source_type,
                **data,
            }
        )


class CopilotRagJsonTablesPreviewApiView(APIView):
    """GET preview das tabelas cloud/marketplace disponiveis para indexar."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            cliente_id = int(request.query_params.get("cliente_id") or _default_cliente_id())
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id invalido."}, status=400)
        modulo = (request.query_params.get("modulo") or "").strip().lower() or None
        include_ctx = request.query_params.get("include_contexto", "1").lower() not in ("0", "false", "no")
        data = preview_monolith_tables_for_rag(
            cliente_id=cliente_id,
            modulo=modulo,
            include_contexto_texto=include_ctx,
        )
        return Response(data)


@method_decorator(csrf_exempt, name="dispatch")
class CopilotRagJsonSyncTablesView(View):
    """POST /copilot/rag-json/sync-tables/ — busca tabelas monolito e indexa no Qdrant."""

    def post(self, request):
        data: dict = {}
        if request.content_type and "application/json" in request.content_type:
            try:
                data = json.loads(request.body or b"{}")
            except json.JSONDecodeError:
                return JsonResponse({"detail": "JSON invalido."}, status=400)
        else:
            data = {
                "cliente_id": request.POST.get("cliente_id"),
                "modulo": request.POST.get("modulo"),
                "include_contexto_texto": request.POST.get("include_contexto_texto", "true"),
                "force_reindex": request.POST.get("force_reindex", "true"),
                "dry_run": request.POST.get("dry_run", "false"),
            }

        try:
            cliente_id = int(data.get("cliente_id") or _default_cliente_id())
        except (TypeError, ValueError):
            return JsonResponse({"detail": "cliente_id obrigatorio."}, status=400)

        modulo = (data.get("modulo") or data.get("module") or "").strip().lower() or None
        include_ctx = data.get("include_contexto_texto", True)
        if isinstance(include_ctx, str):
            include_ctx = include_ctx.lower() in ("1", "true", "on", "yes")
        force = data.get("force_reindex", True)
        if isinstance(force, str):
            force = force.lower() in ("1", "true", "on", "yes")
        dry_run = data.get("dry_run", False)
        if isinstance(dry_run, str):
            dry_run = dry_run.lower() in ("1", "true", "on", "yes")

        try:
            result = sync_monolith_tables_to_rag(
                cliente_id=cliente_id,
                modulo=modulo,
                include_contexto_texto=include_ctx,
                force_reindex=force,
                dry_run=dry_run,
            )
        except ValueError as exc:
            return JsonResponse({"ok": False, "detail": str(exc)}, status=400)
        except Exception as exc:
            return JsonResponse({"ok": False, "detail": str(exc)}, status=503)

        status = 200 if result.get("ok") else 202
        if result.get("dry_run"):
            status = 200
        elif result.get("error") and not result.get("results"):
            status = 400
        return JsonResponse(result, status=status)


@method_decorator(csrf_exempt, name="dispatch")
class CopilotRagJsonReprocessAllView(View):
    """POST /copilot/rag-json/reprocess-all/ — reprocessa toda a base RAG do cliente."""

    def post(self, request):
        data: dict = {}
        if request.content_type and "application/json" in request.content_type:
            try:
                data = json.loads(request.body or b"{}")
            except json.JSONDecodeError:
                return JsonResponse({"detail": "JSON invalido."}, status=400)
        else:
            data = {
                "cliente_id": request.POST.get("cliente_id"),
                "modulo": request.POST.get("modulo"),
                "source_type": request.POST.get("source_type"),
                "only_failed": request.POST.get("only_failed", "false"),
                "include_monolith_tables": request.POST.get("include_monolith_tables", "true"),
                "include_contexto_texto": request.POST.get("include_contexto_texto", "true"),
                "purge_before_reindex": request.POST.get("purge_before_reindex", "true"),
            }

        try:
            cliente_id = int(data.get("cliente_id") or _default_cliente_id())
        except (TypeError, ValueError):
            return JsonResponse({"detail": "cliente_id obrigatorio."}, status=400)

        modulo = (data.get("modulo") or data.get("module") or "").strip().lower() or None
        source_type = (data.get("source_type") or "").strip().lower() or None

        def _bool(val: object, default: bool = False) -> bool:
            if isinstance(val, bool):
                return val
            if isinstance(val, str):
                return val.lower() in ("1", "true", "on", "yes")
            return default

        try:
            result = reprocess_rag_base(
                cliente_id=cliente_id,
                modulo=modulo,
                source_type=source_type,
                only_failed=_bool(data.get("only_failed"), False),
                purge_before_reindex=_bool(data.get("purge_before_reindex"), True),
                include_monolith_tables=_bool(data.get("include_monolith_tables"), True),
                include_contexto_texto=_bool(data.get("include_contexto_texto"), True),
            )
        except ValueError as exc:
            return JsonResponse({"ok": False, "detail": str(exc)}, status=400)
        except Exception as exc:
            return JsonResponse({"ok": False, "detail": str(exc)}, status=503)

        status = 200 if result.get("ok") else 207
        return JsonResponse(result, status=status)


@method_decorator(csrf_exempt, name="dispatch")
class CopilotRagJsonIntegrateView(View):
    """POST /copilot/rag-json/integrate/ — dispara integracao (botao da pagina)."""

    def post(self, request):
        data: dict = {}
        if request.content_type and "application/json" in request.content_type:
            try:
                data = json.loads(request.body or b"{}")
            except json.JSONDecodeError:
                return JsonResponse({"detail": "JSON invalido no corpo."}, status=400)
        else:
            payload_raw = request.POST.get("payload") or request.POST.get("json") or ""
            if payload_raw:
                try:
                    data["payload"] = json.loads(payload_raw)
                except json.JSONDecodeError:
                    return JsonResponse({"detail": "Campo payload nao e JSON valido."}, status=400)
            data.update(
                {
                    "cliente_id": request.POST.get("cliente_id"),
                    "modulo": request.POST.get("modulo") or request.POST.get("module"),
                    "record_id": request.POST.get("record_id"),
                    "titulo": request.POST.get("titulo") or request.POST.get("title"),
                    "chunk_strategy": request.POST.get("chunk_strategy") or "context",
                    "force_reindex": request.POST.get("force_reindex", "true"),
                }
            )
            meta_raw = request.POST.get("source_metadata")
            if meta_raw:
                try:
                    data["source_metadata"] = json.loads(meta_raw)
                except json.JSONDecodeError:
                    return JsonResponse({"detail": "source_metadata invalido."}, status=400)

        kwargs, bad = _parse_rag_json_ingest_body(data)
        if bad is not None:
            return JsonResponse(bad.data, status=bad.status_code)

        force = data.get("force_reindex", True)
        if isinstance(force, str):
            force = force.lower() in ("1", "true", "on", "yes")
        kwargs["force_reindex"] = bool(force)

        try:
            doc = ingest_system_json_record(**kwargs)
        except ValueError as exc:
            return JsonResponse({"ok": False, "detail": str(exc)}, status=400)
        except Exception as exc:
            return JsonResponse({"ok": False, "detail": str(exc)}, status=503)

        ok = doc.status == CopilotRagDocument.Status.INDEXED
        return JsonResponse(
            {
                "ok": ok,
                "message": (
                    "Registro indexado no RAG com sucesso."
                    if ok
                    else f"Documento gravado com status: {doc.get_status_display()}."
                ),
                "document": {
                    "id": doc.pk,
                    "rag_document_id": doc.rag_document_id,
                    "status": doc.status,
                    "status_label": doc.get_status_display(),
                    "chunks_count": doc.chunks_count,
                    "extracted_chars": doc.extracted_chars,
                    "cliente_id": doc.cliente_id,
                    "modulo": doc.modulo,
                    "source_record_id": doc.source_record_id,
                    "error_message": doc.error_message or None,
                    "admin_url": f"/admin/cloud_marketplace_copilot/copilotragdocument/{doc.pk}/change/",
                },
            },
            status=201 if ok else 202,
        )
