from django.conf import settings
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from cloud_marketplace_copilot.models import (
    CopilotAuditLog,
    CopilotContextoTexto,
    CopilotModule,
    CopilotRagDocument,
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
from cloud_marketplace_copilot.services.rag_document_json import ingest_system_json_record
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
            rag_composition=data.get("rag_composition")
            if isinstance(data.get("rag_composition"), dict)
            else None,
        )
        return Response(result, status=status.HTTP_201_CREATED)


def _parse_rag_json_ingest_body(data: dict) -> tuple[dict, Response | None]:
    """Valida corpo da ingestao JSON RAG; retorna kwargs ou Response de erro."""
    try:
        cliente_id = int(data.get("cliente_id"))
    except (TypeError, ValueError):
        return {}, Response({"detail": "cliente_id obrigatorio (inteiro)."}, status=status.HTTP_400_BAD_REQUEST)

    modulo = (data.get("modulo") or data.get("module") or "").strip().lower()
    if not modulo:
        return {}, Response({"detail": "modulo obrigatorio (cloud, marketplace ou both)."}, status=status.HTTP_400_BAD_REQUEST)
    if modulo not in {c.value for c in CopilotModule}:
        return {}, Response(
            {"detail": f"modulo invalido: {modulo}. Use cloud, marketplace ou both."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    payload = data.get("payload")
    if payload is None:
        payload = data.get("json") or data.get("registro")
    if payload is None:
        return {}, Response({"detail": "payload obrigatorio (objeto ou lista JSON)."}, status=status.HTTP_400_BAD_REQUEST)
    if not isinstance(payload, (dict, list)):
        return {}, Response({"detail": "payload deve ser objeto JSON ou lista."}, status=status.HTTP_400_BAD_REQUEST)

    source_meta = data.get("source_metadata")
    if source_meta is not None and not isinstance(source_meta, dict):
        return {}, Response({"detail": "source_metadata deve ser objeto."}, status=status.HTTP_400_BAD_REQUEST)

    return {
        "cliente_id": cliente_id,
        "modulo": modulo,
        "payload": payload,
        "titulo": data.get("titulo") or data.get("title"),
        "record_id": data.get("record_id") or data.get("registro_id") or data.get("id"),
        "source_metadata": source_meta,
        "collection": str(data.get("collection") or ""),
        "chunk_strategy": str(data.get("chunk_strategy") or "context"),
        "force_reindex": bool(data.get("force_reindex", True)),
    }, None


class FastApiRagJsonIngestView(APIView):
    """
    POST /api/copilot/fastapi/rag/ingest-json/

    Recebe JSON gerado pelo sistema, grava como arquivo .json em Documentos RAG,
    indexa no Qdrant (cliente_id e modulo obrigatorios).
    Header: X-Copilot-Persist-Token (mesmo token do persist-chat).
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_persist_token(request)
        if err:
            return err
        data = request.data if isinstance(request.data, dict) else {}
        kwargs, bad = _parse_rag_json_ingest_body(data)
        if bad:
            return bad
        try:
            doc = ingest_system_json_record(**kwargs)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(
            {
                "document_id": doc.pk,
                "rag_document_id": doc.rag_document_id,
                "status": doc.status,
                "chunks_count": doc.chunks_count,
                "extracted_chars": doc.extracted_chars,
                "cliente_id": doc.cliente_id,
                "modulo": doc.modulo,
                "source_record_id": doc.source_record_id,
                "error_message": doc.error_message or None,
            },
            status=status.HTTP_201_CREATED if doc.status == CopilotRagDocument.Status.INDEXED else status.HTTP_202_ACCEPTED,
        )


class CopilotRagJsonIngestView(APIView):
    """
    POST /api/v1/copilot/rag/ingest-json/

    Mesma ingestao JSON, autenticado (JWT/session) para apps internas.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        kwargs, bad = _parse_rag_json_ingest_body(data)
        if bad:
            return bad
        try:
            doc = ingest_system_json_record(**kwargs)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(
            {
                "document_id": doc.pk,
                "rag_document_id": doc.rag_document_id,
                "status": doc.status,
                "chunks_count": doc.chunks_count,
                "cliente_id": doc.cliente_id,
                "modulo": doc.modulo,
                "source_record_id": doc.source_record_id,
            },
            status=status.HTTP_201_CREATED if doc.status == CopilotRagDocument.Status.INDEXED else status.HTTP_202_ACCEPTED,
        )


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


class FastApiClienteContextView(APIView):
    """
    GET /api/v1/copilot/fastapi/cliente-context/

    Cesta, saldo e VMs do cliente (monólito conversys_apps + banco local).
    Usado pelo cloud-copilot (8020) para responder perguntas sobre cesta sem depender só do RAG.
    """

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

        module = (request.query_params.get("module") or "both").strip().lower()
        if module not in {c.value for c in CopilotModule}:
            module = CopilotModule.BOTH

        from cloud_marketplace_copilot.services.copilot_context_texts import (
            merge_copilot_contexto_textos_into_context,
        )
        from cloud_marketplace_copilot.services.conversys_monolith_context import (
            merge_conversys_monolith_into_context,
        )
        from cloud_marketplace_copilot.services.local_context import build_local_context_snapshot

        context = build_local_context_snapshot(cliente_id, module)
        context = merge_conversys_monolith_into_context(context, cliente_id, module)
        context = merge_copilot_contexto_textos_into_context(context, cliente_id, module)

        cesta = context.get("marketplace_cesta")
        if not isinstance(cesta, list):
            cesta = []
        return Response(
            {
                "cliente_id": cliente_id,
                "module": module,
                "marketplace_cesta": cesta,
                "marketplace_saldo": context.get("marketplace_saldo"),
                "vms": context.get("vms") or [],
                "conversys_monolith": context.get("conversys_monolith"),
                "conversys_apps_configured": bool(
                    (context.get("conversys_monolith") or {}).get("conversys_apps_configured")
                ),
            }
        )


class FastApiClienteLlmConfigView(APIView):
    """Configuração LLM do cliente (ParametroCliente) para o cloud-copilot."""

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

        from cloud_marketplace_copilot.services.copilot_llm_parametro import (
            config_to_api_dict,
            load_cliente_llm_config,
        )

        cfg = load_cliente_llm_config(cliente_id)
        return Response(config_to_api_dict(cfg))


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
