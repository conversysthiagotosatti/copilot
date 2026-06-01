from django.db import models
from django.db.models import Q


class CopilotModule(models.TextChoices):
    CLOUD = "cloud", "Cloud"
    MARKETPLACE = "marketplace", "Marketplace"
    BOTH = "both", "Cloud + Marketplace"


class CopilotTenantConfig(models.Model):
    """Configuracao por cliente (tenant Conversys = clientes.Cliente.id)."""

    cliente_id = models.PositiveIntegerField(unique=True, db_index=True)
    module = models.CharField(
        max_length=20,
        choices=CopilotModule.choices,
        default=CopilotModule.BOTH,
    )
    enabled = models.BooleanField(default=True)
    system_prompt = models.TextField(
        blank=True,
        default="",
        help_text=(
            "Fallback se nao houver ParametroCliente COPILOT_SYSTEM_PROMPT. "
            "Preferir parametro do cliente para a camada SYSTEM no runtime."
        ),
    )
    tools_enabled = models.JSONField(default=list, blank=True)
    max_tokens = models.PositiveIntegerField(default=1024)
    fine_tuned_model = models.CharField(
        max_length=128,
        blank=True,
        default="",
        help_text="Modelo OpenAI fine-tuned ativo (ex. ft:gpt-4o-mini:org:xxx). Vazio = modelo padrao.",
    )
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Configuracao do copilot"
        verbose_name_plural = "Configuracoes do copilot"

    def __str__(self) -> str:
        return f"cliente={self.cliente_id} ({self.module})"


class CopilotSession(models.Model):
    cliente_id = models.PositiveIntegerField(db_index=True)
    user_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)
    external_session_id = models.CharField(
        max_length=256,
        blank=True,
        default="",
        db_index=True,
        help_text="ID de sessao do cliente (ex. session_id do FastAPI / playground).",
    )
    module = models.CharField(max_length=20, choices=CopilotModule.choices, default=CopilotModule.BOTH)
    title = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at",)
        indexes = [
            models.Index(fields=["cliente_id", "-updated_at"]),
            models.Index(fields=["cliente_id", "external_session_id"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["cliente_id", "external_session_id"],
                condition=~Q(external_session_id=""),
                name="uniq_copilot_session_cliente_external",
            ),
        ]

    def __str__(self) -> str:
        return self.title or f"Sessao {self.pk} (cliente {self.cliente_id})"


class LlmTokenPrice(models.Model):
    """Preco de referencia por milhao de tokens (USD), vigente por periodo."""

    model_key = models.CharField(
        max_length=128,
        db_index=True,
        help_text="Identificador do modelo (ex. gpt-4o-mini). Use 'default' como fallback.",
    )
    display_name = models.CharField(max_length=200)
    input_usd_per_1m = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        help_text="USD por 1M tokens de entrada (prompt).",
    )
    output_usd_per_1m = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        help_text="USD por 1M tokens de saida (completion).",
    )
    currency = models.CharField(max_length=8, default="USD")
    active = models.BooleanField(default=True)
    effective_from = models.DateTimeField(
        help_text="Inicio da vigencia desta tabela de preco.",
    )
    effective_until = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Fim da vigencia (vazio = sem expiracao).",
    )
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("model_key", "-effective_from")
        verbose_name = "Preco LLM (por 1M tokens)"
        verbose_name_plural = "Precos LLM (por 1M tokens)"
        indexes = [
            models.Index(fields=["model_key", "active", "-effective_from"]),
        ]

    def __str__(self) -> str:
        return (
            f"{self.display_name}: in ${self.input_usd_per_1m}/1M · "
            f"out ${self.output_usd_per_1m}/1M"
        )


class CopilotMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"
        SYSTEM = "system", "System"
        TOOL = "tool", "Tool"

    session = models.ForeignKey(CopilotSession, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=16, choices=Role.choices)
    content = models.TextField()
    tokens = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Total de tokens (resposta LLM) ou estimativa grosseira (mensagem usuario).",
    )
    prompt_tokens = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Tokens de entrada na chamada ao LLM (apenas assistant/OpenAI).",
    )
    completion_tokens = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Tokens de saida na chamada ao LLM (apenas assistant/OpenAI).",
    )
    llm_model = models.CharField(
        max_length=128,
        blank=True,
        default="",
        db_index=True,
        help_text="Modelo LLM (ex. gpt-4o-mini) ou motor rules/conversys_cloud_engine.",
    )
    consulted_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Data e hora da consulta (turno de chat / chamada LLM).",
    )
    estimated_cost_usd = models.DecimalField(
        max_digits=12,
        decimal_places=6,
        null=True,
        blank=True,
        help_text="Custo estimado em USD conforme tabela vigente na consulted_at.",
    )
    llm_context = models.TextField(
        blank=True,
        default="",
        help_text="Prompt completo enviado ao LLM neste turno (quando aplicavel).",
    )
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)

    def __str__(self) -> str:
        return f"{self.role}: {self.content[:40]}..."


class CopilotMessageImage(models.Model):
    """Imagem anexada a uma mensagem do usuario (validacao cloud/marketplace)."""

    message = models.ForeignKey(
        CopilotMessage,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(
        upload_to="copilot/messages/%Y/%m/",
        help_text="Imagem colada/anexada pelo usuario.",
    )
    original_filename = models.CharField(max_length=255, blank=True, default="")
    mime_type = models.CharField(max_length=64, blank=True, default="")
    pertinent = models.BooleanField(default=False)
    relevance_score = models.FloatField(null=True, blank=True)
    validation_reason = models.TextField(blank=True, default="")
    vision_summary = models.TextField(blank=True, default="")
    rejected = models.BooleanField(default=False)
    reject_reason = models.CharField(max_length=512, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")
        verbose_name = "Imagem da mensagem"
        verbose_name_plural = "Imagens da mensagem"

    def __str__(self) -> str:
        flag = "ok" if self.pertinent else "rejeitada"
        return f"img#{self.pk} msg={self.message_id} ({flag})"


class CopilotTrace(models.Model):
    """Telemetria de chamadas (latencia, intent, endpoint)."""

    cliente_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)
    session = models.ForeignKey(
        CopilotSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="traces",
    )
    endpoint = models.CharField(max_length=128)
    intent = models.CharField(max_length=64, blank=True, default="")
    status_code = models.PositiveSmallIntegerField(default=200)
    latency_ms = models.PositiveIntegerField(default=0)
    request_meta = models.JSONField(default=dict, blank=True)
    response_meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["cliente_id", "-created_at"])]


class CopilotAuditLog(models.Model):
    class Level(models.TextChoices):
        DEBUG = "debug", "Debug"
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        ERROR = "error", "Error"

    cliente_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)
    source = models.CharField(max_length=64, default="copilot")
    level = models.CharField(max_length=16, choices=Level.choices, default=Level.INFO)
    message = models.TextField()
    extra = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)


class CopilotContextoTexto(models.Model):
    """Texto livre para enriquecer o contexto enviado ao LLM (glossarios, politicas, exemplos)."""

    cliente_id = models.PositiveIntegerField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Em branco: aplica a todos os clientes.",
    )
    modulo = models.CharField(
        max_length=20,
        choices=CopilotModule.choices,
        default=CopilotModule.BOTH,
        db_index=True,
    )
    chave = models.SlugField(
        max_length=120,
        blank=True,
        default="",
        help_text="Identificador opcional (ex.: glossario-cesta).",
    )
    titulo = models.CharField(max_length=200)
    conteudo = models.TextField()
    ordem = models.PositiveSmallIntegerField(default=0)
    ativo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("cliente_id", "ordem", "id")
        verbose_name = "Texto de contexto (copilot)"
        verbose_name_plural = "Textos de contexto (copilot)"
        indexes = [
            models.Index(fields=["ativo", "modulo", "ordem"]),
        ]

    def __str__(self) -> str:
        scope = f"cliente {self.cliente_id}" if self.cliente_id else "global"
        return f"{self.titulo} ({scope})"


def copilot_rag_document_upload_to(instance: "CopilotRagDocument", filename: str) -> str:
    import uuid

    cid = instance.cliente_id or 0
    stem = instance.pk or uuid.uuid4().hex[:12]
    safe = (filename or "file").replace("..", "").replace("/", "_").replace("\\", "_")
    return f"rag_documents/{cid}/{stem}_{safe}"


class CopilotRagDocument(models.Model):
    """Documento de arquivo (PDF, Office, CSV, JSON, etc.) indexado no RAG via cloud-copilot."""

    class SourceType(models.TextChoices):
        FILE = "file", "Arquivo (upload)"
        SYSTEM_JSON = "system_json", "Registro JSON do sistema"

    class Status(models.TextChoices):
        PENDING = "pending", "Aguardando processamento"
        PROCESSING = "processing", "Processando"
        INDEXED = "indexed", "Indexado no RAG"
        FAILED = "failed", "Falha"
        PURGED = "purged", "Removido do RAG"

    cliente_id = models.PositiveIntegerField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Em branco: documento global (todos os clientes).",
    )
    modulo = models.CharField(
        max_length=20,
        choices=CopilotModule.choices,
        default=CopilotModule.BOTH,
        db_index=True,
    )
    titulo = models.CharField(max_length=255)
    source_type = models.CharField(
        max_length=20,
        choices=SourceType.choices,
        default=SourceType.FILE,
        db_index=True,
    )
    source_record_id = models.CharField(
        max_length=128,
        blank=True,
        default="",
        db_index=True,
        help_text="ID do registro de origem (deduplicacao de ingest JSON).",
    )
    source_metadata = models.JSONField(
        default=dict,
        blank=True,
        help_text="Metadados do registro de origem (payload auxiliar).",
    )
    arquivo = models.FileField(upload_to=copilot_rag_document_upload_to)
    collection = models.SlugField(
        max_length=120,
        blank=True,
        default="",
        help_text="Colecao Qdrant (vazio = docs-{modulo}).",
    )
    chunk_strategy = models.CharField(
        max_length=16,
        default="auto",
        help_text="auto | semantic | context | fixed",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    rag_document_id = models.CharField(
        max_length=128,
        blank=True,
        default="",
        db_index=True,
        help_text="ID enviado ao cloud-copilot (purge/ingest).",
    )
    chunks_count = models.PositiveIntegerField(default=0)
    extracted_chars = models.PositiveIntegerField(default=0)
    vector_backend = models.CharField(max_length=32, blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    rag_chunks_preview = models.JSONField(
        default=list,
        blank=True,
        help_text="Amostra dos chunks indexados (retorno do ingest).",
    )
    ativo = models.BooleanField(default=True, help_text="Desmarque para remover do RAG.")
    processar_ao_salvar = models.BooleanField(
        default=True,
        help_text="Envia automaticamente para o RAG ao salvar no admin.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at",)
        verbose_name = "Documento RAG (arquivo)"
        verbose_name_plural = "Documentos RAG (arquivos)"
        indexes = [
            models.Index(fields=["status", "ativo"]),
            models.Index(fields=["cliente_id", "modulo"]),
        ]

    def __str__(self) -> str:
        return f"{self.titulo} [{self.get_status_display()}]"

    def ensure_rag_document_id(self) -> str:
        if self.rag_document_id:
            return self.rag_document_id
        return f"rag-doc-{self.pk}"

    def resolved_collection(self) -> str:
        if self.collection:
            return self.collection.strip()
        if self.source_type == self.SourceType.SYSTEM_JSON:
            return "enterprise_docs"
        mod = (self.modulo or "both").lower()
        if mod == "marketplace":
            return "product_catalog"
        return "enterprise_docs"


class CopilotFineTuneExample(models.Model):
    """Par pergunta/resposta ideal para treino supervisionado (JSONL OpenAI)."""

    class Source(models.TextChoices):
        FEEDBACK = "feedback", "Feedback do usuario"
        CORRECTION = "correction", "Correcao manual"
        CHAT_MINED = "chat_mined", "Extraido do historico"

    cliente_id = models.PositiveIntegerField(db_index=True)
    user_prompt = models.TextField()
    ideal_assistant = models.TextField()
    system_prompt = models.TextField(blank=True, default="")
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.FEEDBACK)
    rating = models.SmallIntegerField(
        null=True,
        blank=True,
        help_text="1-5; exemplos com rating>=4 ou approved=True entram no dataset.",
    )
    approved = models.BooleanField(default=False, db_index=True)
    session = models.ForeignKey(
        CopilotSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="finetune_examples",
    )
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Exemplo de fine-tuning"
        verbose_name_plural = "Fine-tuning — exemplos de treino"
        indexes = [
            models.Index(fields=["cliente_id", "approved", "-created_at"]),
        ]


class CopilotFineTuneJob(models.Model):
    """Job de fine-tuning OpenAI por cliente."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pendente"
        UPLOADING = "uploading", "Enviando dataset"
        QUEUED = "queued", "Na fila OpenAI"
        RUNNING = "running", "Em execucao"
        SUCCEEDED = "succeeded", "Concluido"
        FAILED = "failed", "Falhou"
        CANCELLED = "cancelled", "Cancelado"

    cliente_id = models.PositiveIntegerField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    base_model = models.CharField(max_length=128, default="gpt-4o-mini-2024-07-18")
    fine_tuned_model = models.CharField(max_length=256, blank=True, default="")
    openai_job_id = models.CharField(max_length=128, blank=True, default="", db_index=True)
    training_file_id = models.CharField(max_length=128, blank=True, default="")
    examples_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    hyperparameters = models.JSONField(default=dict, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Job de fine-tuning"
        verbose_name_plural = "Fine-tuning — jobs OpenAI"
