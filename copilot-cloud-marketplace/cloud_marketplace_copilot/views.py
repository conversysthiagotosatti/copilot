from django.conf import settings
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from cloud_marketplace_copilot.models import (
    CopilotAuditLog,
    CopilotContextoTexto,
    CopilotSession,
    CopilotTenantConfig,
    CopilotTrace,
)
from cloud_marketplace_copilot.serializers import (
    ChatRequestSerializer,
    ContextRequestSerializer,
    CopilotAuditLogSerializer,
    CopilotContextoTextoSerializer,
    CopilotSessionListSerializer,
    CopilotSessionSerializer,
    CopilotTenantConfigSerializer,
    CopilotTraceSerializer,
)
from cloud_marketplace_copilot.services import CloudMarketplaceChatService, ConversysApiClient
from cloud_marketplace_copilot.services.fastapi_chat_persist import persist_fastapi_chat_turn
from cloud_marketplace_copilot.services.token_usage import coerce_positive_int


def _bearer_from_request(request) -> str | None:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


class HealthView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "status": "ok",
                "service": "copilot-cloud-marketplace",
                "copilot_enabled": settings.COPILOT_ENABLED,
                "conversys_base": settings.CONVERSYS_API_BASE_URL,
            }
        )


class CloudMarketplaceChatView(APIView):
    """
    POST /api/v1/copilot/cloud-marketplace/chat/

    Repassa o JWT do request para as APIs do ambiente-conversys ao montar contexto.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = ChatRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        svc = CloudMarketplaceChatService(bearer_token=_bearer_from_request(request))
        result = svc.chat(
            message=data["message"],
            cliente_id=data["cliente_id"],
            user=request.user,
            session_id=data.get("session_id"),
            module=data.get("module"),
            use_conversys_engine=data.get("use_conversys_engine", False),
            expose_llm_prompt=data.get("expose_llm_prompt", False),
        )
        if result.get("error") == "message_required":
            return Response(result, status=status.HTTP_400_BAD_REQUEST)
        if result.get("error") == "copilot_disabled":
            return Response(result, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(result, status=status.HTTP_200_OK)


class CloudMarketplaceContextView(APIView):
    """GET /api/v1/copilot/cloud-marketplace/context/?cliente_id=1&module=both"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        ser = ContextRequestSerializer(data=request.query_params)
        ser.is_valid(raise_exception=True)
        cliente_id = ser.validated_data["cliente_id"]
        module = ser.validated_data.get("module") or "both"
        api = ConversysApiClient(bearer_token=_bearer_from_request(request))
        snapshot = api.build_context_snapshot(cliente_id, module)
        return Response(snapshot)


class CopilotTenantConfigViewSet(viewsets.ModelViewSet):
    queryset = CopilotTenantConfig.objects.all().order_by("cliente_id")
    serializer_class = CopilotTenantConfigSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ("cliente_id", "module", "enabled")


class CopilotContextoTextoViewSet(viewsets.ModelViewSet):
    """CRUD de textos de contexto injetados no prompt do LLM (Postgres desta aplicacao)."""

    queryset = CopilotContextoTexto.objects.all().order_by("cliente_id", "ordem", "id")
    serializer_class = CopilotContextoTextoSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ("cliente_id", "modulo", "ativo", "chave")


class CopilotSessionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ("cliente_id", "module", "user_id")

    def get_queryset(self):
        return CopilotSession.objects.prefetch_related("messages").order_by("-updated_at")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return CopilotSessionSerializer
        return CopilotSessionListSerializer


class CopilotTraceViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = CopilotTrace.objects.all().order_by("-created_at")
    serializer_class = CopilotTraceSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ("cliente_id", "endpoint", "intent")


class CopilotAuditLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = CopilotAuditLog.objects.all().order_by("-created_at")
    serializer_class = CopilotAuditLogSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ("cliente_id", "level", "source")


class FastApiChatPersistView(APIView):
    """Recebe turnos do cloud-copilot-service para gravar em sessions/messages/traces/logs."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        expected = (getattr(settings, "COPILOT_FASTAPI_PERSIST_TOKEN", "") or "").strip()
        if not expected:
            return Response(
                {"detail": "COPILOT_FASTAPI_PERSIST_TOKEN nao configurado."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        token = (request.headers.get("X-Copilot-Persist-Token") or "").strip()
        if token != expected:
            return Response({"detail": "Token invalido."}, status=status.HTTP_403_FORBIDDEN)

        data = request.data if isinstance(request.data, dict) else {}
        try:
            cliente_id = int(data.get("cliente_id"))
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id obrigatorio."}, status=status.HTTP_400_BAD_REQUEST)

        user_text = (data.get("user_text") or "").strip()
        reply = data.get("reply") or ""
        if not user_text:
            return Response({"detail": "user_text obrigatorio."}, status=status.HTTP_400_BAD_REQUEST)

        raw_uid = data.get("user_id")
        user_id = int(raw_uid) if raw_uid is not None and str(raw_uid).isdigit() else None

        result = persist_fastapi_chat_turn(
            cliente_id=cliente_id,
            external_session_id=str(data.get("external_session_id") or "default"),
            user_id=user_id,
            module=data.get("module"),
            user_text=user_text,
            reply=str(reply),
            model_used=data.get("model_used"),
            latency_ms=int(data.get("latency_ms") or 0),
            status_code=int(data.get("status_code") or 200),
            outcome=str(data.get("outcome") or "success"),
            gated_reason=data.get("gated_reason"),
            citations=data.get("citations") if isinstance(data.get("citations"), list) else [],
            intent=str(data.get("intent") or "general"),
            engine=str(data.get("engine") or "openai"),
            use_rag=bool(data.get("use_rag")),
            prompt_tokens=coerce_positive_int(data.get("prompt_tokens")),
            completion_tokens=coerce_positive_int(data.get("completion_tokens")),
            total_tokens=coerce_positive_int(data.get("total_tokens")),
            metadata=data.get("metadata") if isinstance(data.get("metadata"), dict) else {},
            llm_context=str(data.get("llm_context") or ""),
            user_images=data.get("user_images") if isinstance(data.get("user_images"), list) else [],
        )
        return Response(result, status=status.HTTP_201_CREATED)


def _check_persist_token(request) -> Response | None:
    expected = (getattr(settings, "COPILOT_FASTAPI_PERSIST_TOKEN", "") or "").strip()
    if not expected:
        return Response(
            {"detail": "COPILOT_FASTAPI_PERSIST_TOKEN nao configurado."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    token = (request.headers.get("X-Copilot-Persist-Token") or "").strip()
    if token != expected:
        return Response({"detail": "Token invalido."}, status=status.HTTP_403_FORBIDDEN)
    return None


class FastApiClientePromptView(APIView):
    """System prompt do cliente (ParametroCliente + CopilotTenantConfig) para o cloud-copilot."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        err = _check_persist_token(request)
        if err:
            return err
        try:
            cliente_id = int(request.query_params.get("cliente_id"))
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id obrigatorio."}, status=status.HTTP_400_BAD_REQUEST)

        from cloud_marketplace_copilot.services.system_prompt import (
            CANONICAL_PARAM_NAME,
            resolve_system_prompt,
        )

        prompt = resolve_system_prompt(cliente_id)
        return Response(
            {
                "cliente_id": cliente_id,
                "system_prompt": prompt,
                "param_name": CANONICAL_PARAM_NAME,
            }
        )


class FastApiFineTuneExamplesView(APIView):
    """Lista/exporta exemplos aprovados para fine-tuning (cloud-copilot)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        err = _check_persist_token(request)
        if err:
            return err
        try:
            cliente_id = int(request.query_params.get("cliente_id"))
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id obrigatorio."}, status=status.HTTP_400_BAD_REQUEST)

        from cloud_marketplace_copilot.services.finetuning import (
            examples_to_jsonl_lines,
            list_training_examples,
        )

        approved_only = request.query_params.get("approved_only", "1") not in ("0", "false", "False")
        examples = list_training_examples(cliente_id, approved_only=approved_only)
        fmt = (request.query_params.get("format") or "json").lower()
        if fmt == "jsonl":
            from cloud_marketplace_copilot.services.system_prompt import resolve_system_prompt

            default_system = resolve_system_prompt(cliente_id)
            lines = examples_to_jsonl_lines(examples, default_system=default_system)
            body = "\n".join(lines)
            return Response(body, content_type="application/x-ndjson")
        return Response({"cliente_id": cliente_id, "count": len(examples), "examples": examples})


class FastApiFineTuneFeedbackView(APIView):
    """Registra feedback/correcao como exemplo de treino."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_persist_token(request)
        if err:
            return err
        data = request.data if isinstance(request.data, dict) else {}
        try:
            cliente_id = int(data.get("cliente_id"))
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id obrigatorio."}, status=status.HTTP_400_BAD_REQUEST)

        user_prompt = (data.get("user_prompt") or "").strip()
        ideal_assistant = (data.get("ideal_assistant") or data.get("corrected_reply") or "").strip()
        if not user_prompt or not ideal_assistant:
            return Response(
                {"detail": "user_prompt e ideal_assistant obrigatorios."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from cloud_marketplace_copilot.services.finetuning import create_feedback_example

        rating_raw = data.get("rating")
        rating = int(rating_raw) if rating_raw is not None else None
        row = create_feedback_example(
            cliente_id=cliente_id,
            user_prompt=user_prompt,
            ideal_assistant=ideal_assistant,
            system_prompt=str(data.get("system_prompt") or ""),
            rating=rating,
            approved=bool(data.get("approved")),
            metadata=data.get("metadata") if isinstance(data.get("metadata"), dict) else {},
        )
        return Response(
            {"id": row.id, "approved": row.approved, "cliente_id": cliente_id},
            status=status.HTTP_201_CREATED,
        )


class FastApiFineTuneModelView(APIView):
    """Retorna ou atualiza o modelo fine-tuned ativo do cliente."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        err = _check_persist_token(request)
        if err:
            return err
        try:
            cliente_id = int(request.query_params.get("cliente_id"))
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id obrigatorio."}, status=status.HTTP_400_BAD_REQUEST)

        from cloud_marketplace_copilot.services.finetuning import get_active_fine_tuned_model

        model = get_active_fine_tuned_model(cliente_id)
        return Response({"cliente_id": cliente_id, "fine_tuned_model": model})

    def post(self, request):
        err = _check_persist_token(request)
        if err:
            return err
        data = request.data if isinstance(request.data, dict) else {}
        try:
            cliente_id = int(data.get("cliente_id"))
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id obrigatorio."}, status=status.HTTP_400_BAD_REQUEST)

        from cloud_marketplace_copilot.services.finetuning import set_active_fine_tuned_model

        model_id = str(data.get("fine_tuned_model") or "").strip()
        cfg = set_active_fine_tuned_model(cliente_id, model_id)
        return Response({"cliente_id": cliente_id, "fine_tuned_model": cfg.fine_tuned_model})


class FastApiFineTuneJobSyncView(APIView):
    """Atualiza registro de job fine-tuning (status OpenAI)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_persist_token(request)
        if err:
            return err
        data = request.data if isinstance(request.data, dict) else {}
        job_id = data.get("job_id")
        if not job_id:
            return Response({"detail": "job_id obrigatorio."}, status=status.HTTP_400_BAD_REQUEST)

        from cloud_marketplace_copilot.models import CopilotFineTuneJob
        from cloud_marketplace_copilot.services.finetuning import update_job_from_openai

        try:
            job = CopilotFineTuneJob.objects.get(pk=int(job_id))
        except (CopilotFineTuneJob.DoesNotExist, TypeError, ValueError):
            return Response({"detail": "job nao encontrado."}, status=status.HTTP_404_NOT_FOUND)

        job = update_job_from_openai(
            job,
            openai_job_id=data.get("openai_job_id"),
            training_file_id=data.get("training_file_id"),
            status=data.get("status"),
            fine_tuned_model=data.get("fine_tuned_model"),
            error_message=data.get("error_message"),
        )
        return Response(
            {
                "id": job.id,
                "status": job.status,
                "fine_tuned_model": job.fine_tuned_model,
                "openai_job_id": job.openai_job_id,
            }
        )

    def put(self, request):
        """Cria registro de job local antes de chamar OpenAI."""
        err = _check_persist_token(request)
        if err:
            return err
        data = request.data if isinstance(request.data, dict) else {}
        try:
            cliente_id = int(data.get("cliente_id"))
        except (TypeError, ValueError):
            return Response({"detail": "cliente_id obrigatorio."}, status=status.HTTP_400_BAD_REQUEST)

        from cloud_marketplace_copilot.services.finetuning import create_job_record

        job = create_job_record(
            cliente_id=cliente_id,
            base_model=str(data.get("base_model") or "gpt-4o-mini-2024-07-18"),
            examples_count=int(data.get("examples_count") or 0),
            hyperparameters=data.get("hyperparameters") if isinstance(data.get("hyperparameters"), dict) else {},
        )
        return Response({"id": job.id, "status": job.status}, status=status.HTTP_201_CREATED)
