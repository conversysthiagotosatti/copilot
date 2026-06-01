"""Tela e API de configuração de LLM (ParametroCliente)."""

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

from cloud_marketplace_copilot.services.copilot_llm_parametro import (
    config_to_api_dict,
    load_cliente_llm_config,
    save_cliente_llm_config,
)
from cloud_marketplace_copilot.services.marketplace_dashboard import list_dashboard_clientes


def _default_cliente_id() -> int:
    raw = getattr(settings, "COPILOT_DEFAULT_CLIENTE_ID", 1)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 1


class CopilotLlmConfigPageView(View):
    """Página dedicada à configuração de LLM por cliente."""

    def get(self, request):
        cliente_id = int(request.GET.get("cliente_id") or _default_cliente_id())
        cfg = load_cliente_llm_config(cliente_id)
        return render(
            request,
            "copilot/llm_config.html",
            {
                "clientes": list_dashboard_clientes(),
                "selected_cliente_id": cliente_id,
                "config": config_to_api_dict(cfg),
            },
        )


class CopilotLlmConfigApiView(APIView):
    """GET/POST configuração LLM (ParametroCliente)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            cliente_id = int(request.query_params.get("cliente_id") or _default_cliente_id())
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id inválido."}, status=400)
        cfg = load_cliente_llm_config(cliente_id)
        return Response(config_to_api_dict(cfg))

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        if not data and request.body:
            try:
                data = json.loads(request.body)
            except json.JSONDecodeError:
                return Response({"detail": "JSON inválido."}, status=400)
        try:
            cliente_id = int(data.get("cliente_id") or _default_cliente_id())
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id obrigatório."}, status=400)

        cfg = save_cliente_llm_config(
            cliente_id,
            provider=str(data.get("provider") or "openai"),
            model=str(data.get("model") or "gpt-4o-mini"),
            version=str(data.get("version") or "").strip() or None,
            default_override=str(data.get("default_override") or "").strip() or None,
            intent_use_default=bool(data.get("intent_use_default", True)),
        )
        return Response(
            {
                "ok": True,
                "message": "Configuração gravada em ParametroCliente.",
                "config": config_to_api_dict(cfg),
            }
        )


@method_decorator(csrf_exempt, name="dispatch")
class CopilotLlmConfigFormView(View):
    """POST via formulário HTML (sem DRF)."""

    def post(self, request):
        try:
            cliente_id = int(request.POST.get("cliente_id") or _default_cliente_id())
        except (TypeError, ValueError):
            return JsonResponse({"detail": "cliente_id inválido."}, status=400)
        intent_raw = request.POST.get("intent_use_default")
        intent_use = intent_raw in ("on", "true", "1", "yes")
        cfg = save_cliente_llm_config(
            cliente_id,
            provider=request.POST.get("provider") or "openai",
            model=request.POST.get("model") or "gpt-4o-mini",
            version=(request.POST.get("version") or "").strip() or None,
            default_override=(request.POST.get("default_override") or "").strip() or None,
            intent_use_default=intent_use,
        )
        return JsonResponse(
            {
                "ok": True,
                "message": "Configuração gravada em ParametroCliente.",
                "config": config_to_api_dict(cfg),
            }
        )
