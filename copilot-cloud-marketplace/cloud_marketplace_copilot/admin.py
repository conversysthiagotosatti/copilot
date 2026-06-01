from django.contrib import admin
from django.shortcuts import get_object_or_404, render
from django.urls import path, reverse
from django.utils.html import format_html, mark_safe

from django.conf import settings

from clientes.models import Cliente
from cloud_marketplace_copilot.models import (
    CopilotAuditLog,
    CopilotContextoTexto,
    CopilotFineTuneExample,
    CopilotFineTuneJob,
    CopilotMessage,
    CopilotMessageImage,
    CopilotRagDocument,
    CopilotSession,
    CopilotTenantConfig,
    CopilotTrace,
    LlmTokenPrice,
)
from cloud_marketplace_copilot.services.rag_composition import (
    list_rag_messages,
    message_rag_composition,
)
from cloud_marketplace_copilot.services.rag_document import process_rag_document, purge_rag_document
from cloud_marketplace_copilot.services.rag_explorer import explore_rag


class CopilotMessageImageInline(admin.TabularInline):
    model = CopilotMessageImage
    extra = 0
    fields = (
        "image",
        "pertinent",
        "relevance_score",
        "validation_reason",
        "vision_summary",
        "rejected",
        "created_at",
    )
    readonly_fields = ("created_at",)
    can_delete = False


class CopilotMessageInline(admin.TabularInline):
    model = CopilotMessage
    extra = 0
    fields = (
        "role",
        "content_preview",
        "llm_context_preview",
        "consulted_at",
        "estimated_cost_usd",
        "tokens",
        "prompt_tokens",
        "completion_tokens",
        "llm_model",
        "created_at",
    )
    readonly_fields = fields
    can_delete = False

    @admin.display(description="Conteudo")
    def content_preview(self, obj: CopilotMessage) -> str:
        if not obj.content:
            return "—"
        t = obj.content.strip()
        return t[:120] + ("…" if len(t) > 120 else "")

    @admin.display(description="Contexto LLM")
    def llm_context_preview(self, obj: CopilotMessage) -> str:
        t = (obj.llm_context or "").strip()
        if not t:
            return "—"
        return t[:200] + ("…" if len(t) > 200 else "")


@admin.register(CopilotTenantConfig)
class CopilotTenantConfigAdmin(admin.ModelAdmin):
    list_display = ("cliente_id", "cliente_nome", "module", "enabled", "max_tokens", "updated_at")
    list_filter = ("module", "enabled")
    search_fields = ("cliente_id", "system_prompt")
    list_editable = ("enabled",)
    readonly_fields = ("created_at", "updated_at")

    fieldsets = (
        (None, {"fields": ("cliente_id", "module", "enabled", "max_tokens")}),
        (
            "Prompt e ferramentas",
            {
                "fields": ("system_prompt", "tools_enabled", "fine_tuned_model", "metadata"),
                "description": (
                    "O prompt SYSTEM do LLM vem primeiro de ParametroCliente "
                    "(nome COPILOT_SYSTEM_PROMPT). Este campo e fallback."
                ),
            },
        ),
        ("Auditoria", {"fields": ("created_at", "updated_at")}),
    )

    @admin.display(description="Cliente")
    def cliente_nome(self, obj: CopilotTenantConfig) -> str:
        c = Cliente.objects.filter(pk=obj.cliente_id).first()
        if not c:
            return f"#{obj.cliente_id}"
        url = reverse("admin:clientes_cliente_change", args=[c.pk])
        return format_html('<a href="{}">{}</a>', url, c.nome)


@admin.register(CopilotContextoTexto)
class CopilotContextoTextoAdmin(admin.ModelAdmin):
    list_display = ("id", "titulo", "cliente_id", "modulo", "chave", "ordem", "ativo", "updated_at")
    list_filter = ("modulo", "ativo")
    search_fields = ("titulo", "chave", "conteudo")
    list_editable = ("ordem", "ativo")
    ordering = ("cliente_id", "ordem", "id")


class CopilotRagExplorerAdminMixin:
    """URL admin para explorar conteudo indexado no RAG."""

    def get_urls(self):
        urls = super().get_urls()
        opts = self.model._meta
        custom = [
            path(
                "explorar-rag/",
                self.admin_site.admin_view(self.rag_explorer_view),
                name=f"{opts.app_label}_{opts.model_name}_explorar_rag",
            ),
        ]
        return custom + urls

    def rag_explorer_view(self, request):
        from cloud_marketplace_copilot.models import CopilotModule

        cliente_id = request.GET.get("cliente_id", "") or getattr(
            settings, "COPILOT_DEFAULT_CLIENTE_ID", "1"
        )
        modulo = request.GET.get("modulo") or CopilotModule.BOTH
        collection = (request.GET.get("collection") or "").strip()
        document_id = (request.GET.get("document_id") or "").strip()
        query = (request.GET.get("query") or "").strip()

        ctx: dict = {
            "title": "Explorar conteudo RAG",
            "cliente_id": cliente_id,
            "modulo": modulo,
            "collection": collection,
            "document_id": document_id,
            "query": query,
            "modulos": CopilotModule.choices,
            "chunks": [],
            "error": None,
            "mode": None,
            "vector_backend": None,
        }

        if request.GET:
            try:
                cid = int(cliente_id) if str(cliente_id).strip() else None
            except ValueError:
                cid = None
            result = explore_rag(
                query=query,
                collection=collection or None,
                document_id=document_id or None,
                cliente_id=cid,
                modulo=modulo,
            )
            ctx["error"] = result.get("error")
            ctx["mode"] = result.get("mode")
            ctx["vector_backend"] = result.get("vector_backend")
            rows = []
            for ch in result.get("chunks") or []:
                meta = ch.get("metadata") if isinstance(ch, dict) else {}
                if not isinstance(meta, dict):
                    meta = {}
                rows.append(
                    {
                        "score": ch.get("score", 0),
                        "text": ch.get("text", ""),
                        "document_id": meta.get("document_id", ch.get("id", "")),
                    }
                )
            ctx["chunks"] = rows

        return render(request, "admin/rag_explorer.html", ctx)


class CopilotRagCompositionAdminMixin:
    """URLs admin para inspecionar composicao RAG por mensagem de chat."""

    def get_urls(self):
        urls = super().get_urls()
        opts = self.model._meta
        custom = [
            path(
                "composicao-rag/",
                self.admin_site.admin_view(self.rag_composition_list_view),
                name=f"{opts.app_label}_{opts.model_name}_composicao_rag",
            ),
            path(
                "composicao-rag/<int:message_id>/",
                self.admin_site.admin_view(self.rag_composition_detail_view),
                name=f"{opts.app_label}_{opts.model_name}_composicao_rag_detail",
            ),
        ]
        return custom + urls

    def rag_composition_list_view(self, request):
        cliente_id = (request.GET.get("cliente_id") or "").strip()
        session_id = (request.GET.get("session_id") or "").strip()
        cid: int | None = None
        sid: int | None = None
        if cliente_id.isdigit():
            cid = int(cliente_id)
        if session_id.isdigit():
            sid = int(session_id)
        rows = list_rag_messages(cliente_id=cid, session_id=sid, limit=50)
        ctx = {
            "title": "Composicao RAG (turnos de chat)",
            "cliente_id": cliente_id or getattr(settings, "COPILOT_DEFAULT_CLIENTE_ID", "1"),
            "session_id": session_id,
            "rows": rows,
            "detail_url_name": "admin:cloud_marketplace_copilot_copilotmessage_composicao_rag_detail",
        }
        return render(request, "admin/rag_composition_list.html", ctx)

    def rag_composition_detail_view(self, request, message_id: int):
        import json

        msg = get_object_or_404(
            CopilotMessage.objects.select_related("session"),
            pk=message_id,
            role=CopilotMessage.Role.ASSISTANT,
        )
        view = message_rag_composition(msg)
        snap = view.get("snapshot") or {}
        ctx = {
            "title": f"Composicao RAG — mensagem #{msg.pk}",
            "message": msg,
            "view": view,
            "compression_json": json.dumps(snap.get("compression") or {}, indent=2, ensure_ascii=False),
            "judge_json": json.dumps(snap.get("judge") or {}, indent=2, ensure_ascii=False),
            "list_url": reverse("admin:cloud_marketplace_copilot_copilotmessage_composicao_rag"),
            "change_url": reverse(
                "admin:cloud_marketplace_copilot_copilotmessage_change",
                args=[msg.pk],
            ),
        }
        return render(request, "admin/rag_composition_detail.html", ctx)


@admin.register(CopilotRagDocument)
class CopilotRagDocumentAdmin(CopilotRagExplorerAdminMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "titulo",
        "source_type",
        "source_record_id",
        "cliente_id",
        "modulo",
        "status",
        "chunks_count",
        "extracted_chars",
        "ativo",
        "updated_at",
    )
    list_filter = ("status", "source_type", "modulo", "ativo", "chunk_strategy")
    search_fields = ("titulo", "rag_document_id", "source_record_id", "error_message")
    readonly_fields = (
        "status",
        "rag_document_id",
        "chunks_count",
        "extracted_chars",
        "vector_backend",
        "error_message",
        "rag_chunks_preview_display",
        "explorar_rag_link",
        "created_at",
        "updated_at",
    )
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "titulo",
                    "arquivo",
                    "cliente_id",
                    "modulo",
                    "source_type",
                    "source_record_id",
                    "source_metadata",
                    "collection",
                    "chunk_strategy",
                    "ativo",
                    "processar_ao_salvar",
                ),
            },
        ),
        (
            "Indexacao RAG",
            {
                "fields": (
                    "status",
                    "rag_document_id",
                    "chunks_count",
                    "extracted_chars",
                    "vector_backend",
                    "error_message",
                    "rag_chunks_preview_display",
                    "explorar_rag_link",
                ),
            },
        ),
        ("Auditoria", {"fields": ("created_at", "updated_at")}),
    )
    change_list_template = "admin/cloud_marketplace_copilot/copilotragdocument/change_list.html"
    actions = ["reindexar_no_rag", "remover_do_rag", "ver_conteudo_rag"]

    @admin.display(description="Explorar no RAG")
    def explorar_rag_link(self, obj: CopilotRagDocument) -> str:
        if not obj.pk:
            return "—"
        url = reverse("admin:cloud_marketplace_copilot_copilotragdocument_explorar_rag")
        params = f"?document_id={obj.rag_document_id or obj.ensure_rag_document_id()}"
        if obj.cliente_id:
            params += f"&cliente_id={obj.cliente_id}"
        params += f"&modulo={obj.modulo}"
        if obj.collection:
            params += f"&collection={obj.collection}"
        return format_html('<a href="{}{}" target="_blank">Abrir explorador RAG</a>', url, params)

    @admin.display(description="Preview dos chunks")
    def rag_chunks_preview_display(self, obj: CopilotRagDocument) -> str:
        preview = obj.rag_chunks_preview or []
        if not preview:
            return "Sem preview (reindexe o documento)."
        parts = []
        for i, row in enumerate(preview[:12], start=1):
            if isinstance(row, dict):
                text = row.get("text_preview") or row.get("text") or str(row)[:400]
            else:
                text = str(row)[:400]
            parts.append(f"<strong>#{i}</strong><pre style='max-height:120px;overflow:auto'>{text}</pre>")
        return format_html("".join(parts))

    @admin.action(description="Ver conteudo no explorador RAG")
    def ver_conteudo_rag(self, request, queryset):
        doc = queryset.first()
        if not doc:
            return
        url = reverse("admin:cloud_marketplace_copilot_copilotragdocument_explorar_rag")
        params = f"?document_id={doc.ensure_rag_document_id()}"
        if doc.cliente_id:
            params += f"&cliente_id={doc.cliente_id}"
        from django.http import HttpResponseRedirect

        return HttpResponseRedirect(url + params)

    @admin.action(description="Indexar / reindexar no RAG")
    def reindexar_no_rag(self, request, queryset):
        ok = 0
        for doc in queryset:
            if not doc.arquivo:
                continue
            process_rag_document(doc, force=True)
            if doc.status == CopilotRagDocument.Status.INDEXED:
                ok += 1
        self.message_user(request, f"{ok} documento(s) indexado(s) no RAG.")

    @admin.action(description="Remover do RAG (purge)")
    def remover_do_rag(self, request, queryset):
        n = sum(1 for doc in queryset if purge_rag_document(doc))
        self.message_user(request, f"{n} documento(s) removido(s) do indice vetorial.")

    def save_model(self, request, obj, form, change):
        old_name = None
        if change and obj.pk:
            prev = CopilotRagDocument.objects.filter(pk=obj.pk).only("arquivo").first()
            if prev and prev.arquivo:
                old_name = prev.arquivo.name
        super().save_model(request, obj, form, change)
        if not obj.processar_ao_salvar or not obj.ativo or not obj.arquivo:
            if not obj.ativo and obj.status == CopilotRagDocument.Status.INDEXED:
                purge_rag_document(obj)
            return
        file_changed = not change or (old_name != obj.arquivo.name)
        if file_changed or obj.status in (
            CopilotRagDocument.Status.PENDING,
            CopilotRagDocument.Status.FAILED,
        ):
            process_rag_document(obj, force=file_changed)

    def delete_model(self, request, obj):
        if obj.status == CopilotRagDocument.Status.INDEXED:
            purge_rag_document(obj)
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for obj in queryset:
            if obj.status == CopilotRagDocument.Status.INDEXED:
                purge_rag_document(obj)
        super().delete_queryset(request, queryset)


@admin.register(CopilotSession)
class CopilotSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "cliente_id", "module", "title", "msg_count", "rag_composition_link", "updated_at")
    list_filter = ("module", "created_at")
    search_fields = ("title", "cliente_id")
    readonly_fields = ("created_at", "updated_at", "rag_composition_link")
    inlines = [CopilotMessageInline]
    fieldsets = (
        (None, {"fields": ("cliente_id", "user_id", "external_session_id", "module", "title", "rag_composition_link")}),
        ("Auditoria", {"fields": ("created_at", "updated_at")}),
    )

    @admin.display(description="Mensagens")
    def msg_count(self, obj: CopilotSession) -> int:
        return obj.messages.count()

    @admin.display(description="Composicao RAG")
    def rag_composition_link(self, obj: CopilotSession) -> str:
        if not obj.pk:
            return "—"
        url = reverse("admin:cloud_marketplace_copilot_copilotmessage_composicao_rag")
        return format_html(
            '<a href="{}?session_id={}">Ver turnos com RAG</a>',
            url,
            obj.pk,
        )


@admin.register(LlmTokenPrice)
class LlmTokenPriceAdmin(admin.ModelAdmin):
    list_display = (
        "model_key",
        "display_name",
        "input_usd_per_1m",
        "output_usd_per_1m",
        "currency",
        "active",
        "effective_from",
        "effective_until",
    )
    list_filter = ("active", "currency")
    search_fields = ("model_key", "display_name")
    ordering = ("model_key", "-effective_from")


@admin.register(CopilotMessage)
class CopilotMessageAdmin(CopilotRagCompositionAdminMixin, admin.ModelAdmin):
    inlines = [CopilotMessageImageInline]
    change_list_template = "admin/cloud_marketplace_copilot/copilotmessage/change_list.html"
    list_display = (
        "id",
        "session",
        "role",
        "content_preview",
        "rag_composition_link",
        "consulted_at",
        "estimated_cost_usd",
        "llm_model",
        "tokens",
        "prompt_tokens",
        "completion_tokens",
        "created_at",
    )
    list_filter = ("role", "llm_model")
    search_fields = ("content", "llm_model")
    readonly_fields = (
        "session",
        "role",
        "content",
        "llm_context",
        "rag_composition_panel",
        "composicao_rag_admin_link",
        "tokens",
        "prompt_tokens",
        "completion_tokens",
        "llm_model",
        "consulted_at",
        "estimated_cost_usd",
        "metadata",
        "created_at",
    )
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "session",
                    "role",
                    "content",
                    "composicao_rag_admin_link",
                    "llm_context",
                    "rag_composition_panel",
                    "llm_model",
                    "consulted_at",
                ),
            },
        ),
        (
            "Tokens / custo",
            {
                "fields": (
                    "tokens",
                    "prompt_tokens",
                    "completion_tokens",
                    "estimated_cost_usd",
                ),
            },
        ),
        ("Metadata", {"fields": ("metadata", "created_at")}),
    )

    @admin.display(description="Conteudo")
    def content_preview(self, obj: CopilotMessage) -> str:
        t = (obj.content or "").strip()
        return t[:100] + ("…" if len(t) > 100 else "")

    @admin.display(description="RAG")
    def rag_composition_link(self, obj: CopilotMessage) -> str:
        if obj.role != CopilotMessage.Role.ASSISTANT or not obj.pk:
            return "—"
        meta = obj.metadata if isinstance(obj.metadata, dict) else {}
        has = bool(meta.get("rag_composition") or (obj.llm_context or "").strip())
        if not has:
            return "—"
        url = reverse(
            "admin:cloud_marketplace_copilot_copilotmessage_composicao_rag_detail",
            args=[obj.pk],
        )
        return format_html('<a href="{}">Ver composicao</a>', url)

    @admin.display(description="Painel RAG")
    def rag_composition_panel(self, obj: CopilotMessage) -> str:
        if not obj.pk or obj.role != CopilotMessage.Role.ASSISTANT:
            return "—"
        view = message_rag_composition(obj)
        snap = view.get("snapshot") or {}
        parts = [
            "<div style='font-size:13px'>",
            f"<p><strong>RAG ativo:</strong> {'sim' if view.get('has_rag') else 'nao'} · "
            f"<strong>Contexto LLM:</strong> {view.get('llm_context_chars', 0)} chars</p>",
        ]
        if snap:
            parts.append(
                f"<p><strong>Chunks:</strong> {len(snap.get('chunks') or [])} · "
                f"<strong>Contexto RAG:</strong> {snap.get('rag_context_chars', 0)} chars · "
                f"<strong>Latencia RAG:</strong> {(snap.get('latency_ms') or {}).get('rag', '—')} ms</p>"
            )
            comp = snap.get("compression") or {}
            if comp:
                parts.append(f"<p><strong>Compressao:</strong> <code>{comp}</code></p>")
        layers = view.get("layers") or []
        if layers:
            parts.append("<ul>")
            for layer in layers[:8]:
                parts.append(
                    f"<li><strong>{layer.get('label')}</strong> — {layer.get('chars', 0)} chars</li>"
                )
            parts.append("</ul>")
        parts.append("</div>")
        return mark_safe("".join(parts))

    @admin.display(description="Composicao RAG (pagina completa)")
    def composicao_rag_admin_link(self, obj: CopilotMessage) -> str:
        if not obj.pk or obj.role != CopilotMessage.Role.ASSISTANT:
            return "—"
        url = reverse(
            "admin:cloud_marketplace_copilot_copilotmessage_composicao_rag_detail",
            args=[obj.pk],
        )
        return format_html('<a href="{}" target="_blank">Abrir composicao RAG</a>', url)


@admin.register(CopilotTrace)
class CopilotTraceAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "cliente_id",
        "endpoint",
        "intent",
        "status_code",
        "latency_ms",
        "created_at",
    )
    list_filter = ("endpoint", "intent", "status_code")
    search_fields = ("endpoint", "intent", "cliente_id")
    readonly_fields = (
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
    date_hierarchy = "created_at"


@admin.register(CopilotAuditLog)
class CopilotAuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "cliente_id", "level", "source", "message_preview", "created_at")
    list_filter = ("level", "source")
    search_fields = ("message", "cliente_id")
    readonly_fields = ("cliente_id", "source", "level", "message", "extra", "created_at")
    date_hierarchy = "created_at"

    @admin.display(description="Mensagem")
    def message_preview(self, obj: CopilotAuditLog) -> str:
        m = (obj.message or "").strip()
        return m[:100] + ("…" if len(m) > 100 else "")


def _cliente_link(cliente_id: int) -> str:
    c = Cliente.objects.filter(pk=cliente_id).first()
    if not c:
        return f"#{cliente_id}"
    url = reverse("admin:clientes_cliente_change", args=[c.pk])
    return format_html('<a href="{}">{}</a>', url, c.nome)


@admin.register(CopilotFineTuneExample)
class CopilotFineTuneExampleAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "cliente_link",
        "approved",
        "rating",
        "source",
        "prompt_preview",
        "reply_preview",
        "created_at",
    )
    list_filter = ("approved", "source", "rating")
    search_fields = ("user_prompt", "ideal_assistant", "cliente_id", "system_prompt")
    list_editable = ("approved", "rating")
    list_per_page = 50
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    autocomplete_fields = ("session",)
    readonly_fields = ("created_at",)

    fieldsets = (
        (None, {"fields": ("cliente_id", "session", "source", "approved", "rating")}),
        (
            "Treino (par pergunta / resposta ideal)",
            {"fields": ("system_prompt", "user_prompt", "ideal_assistant")},
        ),
        ("Extras", {"fields": ("metadata", "created_at"), "classes": ("collapse",)}),
    )

    @admin.display(description="Cliente")
    def cliente_link(self, obj: CopilotFineTuneExample) -> str:
        return _cliente_link(obj.cliente_id)

    @admin.display(description="Pergunta")
    def prompt_preview(self, obj: CopilotFineTuneExample) -> str:
        t = (obj.user_prompt or "").strip()
        return t[:80] + ("…" if len(t) > 80 else "")

    @admin.display(description="Resposta ideal")
    def reply_preview(self, obj: CopilotFineTuneExample) -> str:
        t = (obj.ideal_assistant or "").strip()
        return t[:80] + ("…" if len(t) > 80 else "")

    @admin.action(description="Aprovar para treino")
    def aprovar_exemplos(self, request, queryset):
        queryset.update(approved=True)

    @admin.action(description="Rejeitar exemplos")
    def rejeitar_exemplos(self, request, queryset):
        queryset.update(approved=False)

    actions = ("aprovar_exemplos", "rejeitar_exemplos")


@admin.register(CopilotFineTuneJob)
class CopilotFineTuneJobAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "cliente_link",
        "status",
        "base_model",
        "fine_tuned_model",
        "examples_count",
        "openai_job_id",
        "created_at",
        "completed_at",
    )
    list_filter = ("status", "base_model")
    search_fields = ("openai_job_id", "fine_tuned_model", "cliente_id", "training_file_id")
    readonly_fields = ("created_at", "updated_at", "completed_at")
    list_per_page = 30
    date_hierarchy = "created_at"
    ordering = ("-created_at",)

    fieldsets = (
        (None, {"fields": ("cliente_id", "status", "base_model", "fine_tuned_model", "examples_count")}),
        (
            "OpenAI",
            {"fields": ("openai_job_id", "training_file_id", "hyperparameters")},
        ),
        (
            "Erro / conclusao",
            {"fields": ("error_message", "completed_at", "metadata")},
        ),
        ("Auditoria", {"fields": ("created_at", "updated_at")}),
    )

    @admin.display(description="Cliente")
    def cliente_link(self, obj: CopilotFineTuneJob) -> str:
        return _cliente_link(obj.cliente_id)
