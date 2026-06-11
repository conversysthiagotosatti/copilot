import json

from django.conf import settings
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView

from cloud_marketplace_copilot.serializers import (
    CestaAddSerializer,
    ChatRequestSerializer,
    ContextRequestSerializer,
    CreditCancelSerializer,
    CreditConfirmSerializer,
    MachineCancelSerializer,
    MachineConfirmSerializer,
)
from cloud_marketplace_copilot.services.marketplace_cesta_acquire import (
    CestaOperationError,
    add_product_to_cesta,
    cesta_add_api_payload,
)
from cloud_marketplace_copilot.services import CloudMarketplaceChatService, ConversysApiClient
from cloud_marketplace_copilot.services.credit_interact import run_credit_cancel, run_credit_confirm
from cloud_marketplace_copilot.services.machine_interact import run_machine_cancel, run_machine_confirm
from cloud_marketplace_copilot.services.copilot_context_texts import merge_copilot_contexto_textos_into_context
from cloud_marketplace_copilot.services.conversys_monolith_context import merge_conversys_monolith_into_context
from cloud_marketplace_copilot.services.local_context import build_local_context_snapshot


def _playground_disabled():
    if not settings.DEBUG:
        return JsonResponse({"detail": "Playground disponivel apenas com DEBUG=true."}, status=404)
    return None


@method_decorator(ensure_csrf_cookie, name="dispatch")
class PromptPlaygroundView(TemplateView):
    template_name = "playground/prompt_tester.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["conversys_api_base"] = settings.CONVERSYS_API_BASE_URL
        ctx["default_cliente_id"] = 1
        return ctx


class PlaygroundChatView(View):
    """Processa chat no processo Django (sem DRF / JWT do copilot)."""

    def post(self, request):
        blocked = _playground_disabled()
        if blocked:
            return blocked
        try:
            data = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"detail": "JSON invalido."}, status=400)

        ser = ChatRequestSerializer(data=data)
        if not ser.is_valid():
            return JsonResponse(ser.errors, status=400)

        vd = ser.validated_data
        conversys_token = (data.get("conversys_token") or "").strip() or None
        local_only = not bool(data.get("use_remote_context"))

        svc = CloudMarketplaceChatService(bearer_token=conversys_token)
        result = svc.chat(
            message=vd["message"],
            cliente_id=vd["cliente_id"],
            user=None,
            session_id=vd.get("session_id"),
            module=vd.get("module"),
            use_conversys_engine=vd.get("use_conversys_engine", False) and not local_only,
            local_only=local_only,
            expose_llm_prompt=True,
        )
        if result.get("error") == "message_required":
            return JsonResponse(result, status=400)
        if result.get("error") == "copilot_disabled":
            return JsonResponse(result, status=503)
        return JsonResponse(result)


class PlaygroundContextView(View):
    """Contexto apenas do banco local (playground)."""

    def get(self, request):
        blocked = _playground_disabled()
        if blocked:
            return blocked
        ser = ContextRequestSerializer(data=request.GET)
        if not ser.is_valid():
            return JsonResponse(ser.errors, status=400)
        vd = ser.validated_data
        use_remote = request.GET.get("use_remote_context", "").lower() in ("1", "true", "yes")
        module = vd.get("module") or "both"
        cliente_id = vd["cliente_id"]

        if use_remote:
            token = (request.GET.get("conversys_token") or "").strip() or None
            snapshot = ConversysApiClient(bearer_token=token).build_context_snapshot(cliente_id, module)
        else:
            snapshot = build_local_context_snapshot(cliente_id, module)
            snapshot = merge_conversys_monolith_into_context(snapshot, cliente_id, module)
            snapshot = merge_copilot_contexto_textos_into_context(snapshot, cliente_id, module)
        return JsonResponse(snapshot)


class PlaygroundCreditConfirmView(View):
    """Confirma crédito pendente no playground (CSRF, sem JWT)."""

    def post(self, request):
        blocked = _playground_disabled()
        if blocked:
            return blocked
        try:
            data = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"detail": "JSON invalido."}, status=400)

        ser = CreditConfirmSerializer(data=data)
        if not ser.is_valid():
            return JsonResponse(ser.errors, status=400)

        vd = ser.validated_data
        result = run_credit_confirm(
            cliente_id=vd["cliente_id"],
            amount=float(vd["amount"]),
            user=None,
            bearer_token=None,
            session_id=vd.get("session_id"),
            external_session_id=vd.get("external_session_id"),
            confirm_token=vd.get("confirm_token"),
            persist_messages=True,
        )
        return JsonResponse(result)


class PlaygroundCreditCancelView(View):
    def post(self, request):
        blocked = _playground_disabled()
        if blocked:
            return blocked
        try:
            data = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"detail": "JSON invalido."}, status=400)

        ser = CreditCancelSerializer(data=data)
        if not ser.is_valid():
            return JsonResponse(ser.errors, status=400)

        vd = ser.validated_data
        result = run_credit_cancel(
            cliente_id=vd["cliente_id"],
            session_id=vd.get("session_id"),
            external_session_id=vd.get("external_session_id"),
            persist_messages=True,
        )
        return JsonResponse(result)


class PlaygroundMachineConfirmView(View):
    def post(self, request):
        blocked = _playground_disabled()
        if blocked:
            return blocked
        try:
            data = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"detail": "JSON invalido."}, status=400)

        ser = MachineConfirmSerializer(data=data)
        if not ser.is_valid():
            return JsonResponse(ser.errors, status=400)

        vd = ser.validated_data
        result = run_machine_confirm(
            cliente_id=vd["cliente_id"],
            user=None,
            bearer_token=None,
            session_id=vd.get("session_id"),
            external_session_id=vd.get("external_session_id"),
            confirm_token=vd.get("confirm_token"),
            persist_messages=True,
        )
        return JsonResponse(result)


class PlaygroundMachineCancelView(View):
    def post(self, request):
        blocked = _playground_disabled()
        if blocked:
            return blocked
        try:
            data = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"detail": "JSON invalido."}, status=400)

        ser = MachineCancelSerializer(data=data)
        if not ser.is_valid():
            return JsonResponse(ser.errors, status=400)

        vd = ser.validated_data
        result = run_machine_cancel(
            cliente_id=vd["cliente_id"],
            session_id=vd.get("session_id"),
            external_session_id=vd.get("external_session_id"),
            persist_messages=True,
        )
        return JsonResponse(result)


class PlaygroundCestaAddView(View):
    """Adiciona produto à cesta (playground Django, CSRF)."""

    def post(self, request):
        blocked = _playground_disabled()
        if blocked:
            return blocked
        try:
            data = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"detail": "JSON invalido."}, status=400)

        ser = CestaAddSerializer(data=data)
        if not ser.is_valid():
            return JsonResponse(ser.errors, status=400)

        vd = ser.validated_data
        try:
            result = add_product_to_cesta(
                cliente_id=vd["cliente_id"],
                catalogo_produto_id=vd["catalogo_produto_id"],
            )
        except CestaOperationError as e:
            return JsonResponse(
                {"error": e.code, "detail": e.detail},
                status=400,
            )
        return JsonResponse(cesta_add_api_payload(result))
