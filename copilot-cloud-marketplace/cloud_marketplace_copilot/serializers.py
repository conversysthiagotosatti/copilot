from decimal import Decimal

from rest_framework import serializers

from cloud_marketplace_copilot.models import (
    CopilotAuditLog,
    CopilotContextoTexto,
    CopilotMessage,
    CopilotMessageImage,
    CopilotModule,
    CopilotSession,
    CopilotTenantConfig,
    CopilotTrace,
)


class CopilotTenantConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = CopilotTenantConfig
        fields = (
            "id",
            "cliente_id",
            "module",
            "enabled",
            "system_prompt",
            "tools_enabled",
            "max_tokens",
            "metadata",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class CopilotContextoTextoSerializer(serializers.ModelSerializer):
    class Meta:
        model = CopilotContextoTexto
        fields = (
            "id",
            "cliente_id",
            "modulo",
            "chave",
            "titulo",
            "conteudo",
            "ordem",
            "ativo",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class CopilotMessageImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = CopilotMessageImage
        fields = (
            "id",
            "image",
            "image_url",
            "original_filename",
            "mime_type",
            "pertinent",
            "relevance_score",
            "validation_reason",
            "vision_summary",
            "rejected",
            "reject_reason",
            "created_at",
        )
        read_only_fields = fields

    def get_image_url(self, obj: CopilotMessageImage) -> str | None:
        if not obj.image:
            return None
        request = self.context.get("request")
        if request:
            return request.build_absolute_uri(obj.image.url)
        return obj.image.url


class CopilotMessageSerializer(serializers.ModelSerializer):
    images = CopilotMessageImageSerializer(many=True, read_only=True)

    class Meta:
        model = CopilotMessage
        fields = (
            "id",
            "role",
            "content",
            "llm_context",
            "images",
            "tokens",
            "prompt_tokens",
            "completion_tokens",
            "llm_model",
            "metadata",
            "created_at",
        )
        read_only_fields = fields


class CopilotSessionSerializer(serializers.ModelSerializer):
    messages = CopilotMessageSerializer(many=True, read_only=True)

    class Meta:
        model = CopilotSession
        fields = (
            "id",
            "cliente_id",
            "user_id",
            "module",
            "title",
            "messages",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class CopilotSessionListSerializer(serializers.ModelSerializer):
    class Meta:
        model = CopilotSession
        fields = ("id", "cliente_id", "user_id", "module", "title", "created_at", "updated_at")


class CreditAddSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    descricao = serializers.CharField(required=False, allow_blank=True, max_length=500)


class CreditConfirmSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    session_id = serializers.IntegerField(required=False, allow_null=True)
    external_session_id = serializers.CharField(required=False, allow_blank=True, max_length=256)
    confirm_token = serializers.CharField(required=False, allow_blank=True, max_length=64)


class CreditCancelSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1)
    session_id = serializers.IntegerField(required=False, allow_null=True)
    external_session_id = serializers.CharField(required=False, allow_blank=True, max_length=256)


class CreditInteractSerializer(serializers.Serializer):
    message = serializers.CharField()
    cliente_id = serializers.IntegerField(min_value=1)
    session_id = serializers.IntegerField(required=False, allow_null=True)
    external_session_id = serializers.CharField(required=False, allow_blank=True, max_length=256)
    module = serializers.ChoiceField(choices=CopilotModule.choices, required=False)


class MachineConfirmSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1)
    session_id = serializers.IntegerField(required=False, allow_null=True)
    external_session_id = serializers.CharField(required=False, allow_blank=True, max_length=256)
    confirm_token = serializers.CharField(required=False, allow_blank=True, max_length=64)


class MachineCancelSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1)
    session_id = serializers.IntegerField(required=False, allow_null=True)
    external_session_id = serializers.CharField(required=False, allow_blank=True, max_length=256)


class MachineInteractSerializer(serializers.Serializer):
    message = serializers.CharField()
    cliente_id = serializers.IntegerField(min_value=1)
    session_id = serializers.IntegerField(required=False, allow_null=True)
    external_session_id = serializers.CharField(required=False, allow_blank=True, max_length=256)
    module = serializers.ChoiceField(choices=CopilotModule.choices, required=False)


class CestaAddSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1)
    catalogo_produto_id = serializers.IntegerField(min_value=1)


class ChatRequestSerializer(serializers.Serializer):
    message = serializers.CharField()
    cliente_id = serializers.IntegerField(min_value=1)
    session_id = serializers.IntegerField(required=False, allow_null=True)
    module = serializers.ChoiceField(choices=CopilotModule.choices, required=False)
    use_conversys_engine = serializers.BooleanField(default=False)
    expose_llm_prompt = serializers.BooleanField(default=False)


class ChatResponseSerializer(serializers.Serializer):
    session_id = serializers.IntegerField()
    cliente_id = serializers.IntegerField()
    module = serializers.CharField()
    intent = serializers.CharField()
    engine = serializers.CharField()
    reply = serializers.CharField()
    conversys = serializers.JSONField(required=False, allow_null=True)


class CopilotTraceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CopilotTrace
        fields = (
            "id",
            "cliente_id",
            "session",
            "endpoint",
            "intent",
            "status_code",
            "latency_ms",
            "request_meta",
            "response_meta",
            "created_at",
        )


class CopilotAuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = CopilotAuditLog
        fields = ("id", "cliente_id", "source", "level", "message", "extra", "created_at")


class ContextRequestSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1)
    module = serializers.ChoiceField(choices=CopilotModule.choices, required=False)
