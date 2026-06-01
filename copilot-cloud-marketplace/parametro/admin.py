from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from cloud_marketplace_copilot.services.copilot_llm_parametro import ALL_LLM_PARAM_NAMES
from cloud_marketplace_copilot.services.system_prompt import CANONICAL_PARAM_NAME
from parametro.models import ParametroCliente


@admin.register(ParametroCliente)
class ParametroClienteAdmin(admin.ModelAdmin):
    list_display = ("id", "cliente_link", "nome", "valor_resumo", "atualizado_em")
    list_filter = ("nome",)
    search_fields = ("nome", "descricao", "valor", "cliente__nome")
    raw_id_fields = ("cliente",)
    readonly_fields = ("criado_em", "atualizado_em")
    list_per_page = 50

    fieldsets = (
        (
            None,
            {
                "fields": ("cliente", "nome"),
                "description": (
                    f"Prompt de sistema: <strong>{CANONICAL_PARAM_NAME}</strong>. "
                    f"LLM do copilot (tela dedicada): {', '.join(ALL_LLM_PARAM_NAMES)}."
                ),
            },
        ),
        ("Conteudo", {"fields": ("descricao", "valor")}),
        ("Auditoria", {"fields": ("criado_em", "atualizado_em")}),
    )

    @admin.display(description="Cliente")
    def cliente_link(self, obj: ParametroCliente) -> str:
        url = reverse("admin:clientes_cliente_change", args=[obj.cliente_id])
        return format_html('<a href="{}">{}</a>', url, obj.cliente)

    @admin.display(description="Valor")
    def valor_resumo(self, obj: ParametroCliente) -> str:
        if not obj.valor:
            return "—"
        v = obj.valor.strip()
        return v[:80] + ("…" if len(v) > 80 else "")
