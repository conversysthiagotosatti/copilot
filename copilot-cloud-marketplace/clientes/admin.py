from django.contrib import admin
from django.utils.html import format_html

from clientes.models import Cidade, Cliente, Pais, UnidadeFederacao
from parametro.models import ParametroCliente


class ParametroClienteInline(admin.TabularInline):
    model = ParametroCliente
    extra = 0
    fields = ("nome", "descricao", "valor", "atualizado_em")
    readonly_fields = ("atualizado_em",)
    show_change_link = True


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "nome",
        "documento",
        "email",
        "ativo_badge",
        "is_prospecto",
        "id_softdesk",
        "atualizado_em",
    )
    list_filter = ("ativo", "is_prospecto")
    search_fields = ("nome", "documento", "email", "codigo_integracao")
    list_per_page = 25
    ordering = ("nome",)
    raw_id_fields = ("cidade",)
    inlines = [ParametroClienteInline]
    readonly_fields = ("criado_em", "atualizado_em")

    fieldsets = (
        (
            "Identificacao",
            {"fields": ("nome", "documento", "email", "telefone", "ativo", "is_prospecto")},
        ),
        (
            "Integracao",
            {"fields": ("codigo_integracao", "id_softdesk", "expense_finance_approver_id")},
        ),
        (
            "Endereco",
            {
                "fields": (
                    "cidade",
                    "endereco",
                    "endereco_numero",
                    "endereco_compl",
                    "bairro",
                    "cep",
                ),
                "classes": ("collapse",),
            },
        ),
        (
            "Aparência (white-label)",
            {
                "fields": (
                    "logotipo",
                    "logotipo_menu",
                    "logotipo_frame",
                    "logotipo_menu_url",
                    "logotipo_frame_url",
                    "sidebar_menu_bg_color",
                    "sidebar_menu_text_color",
                    "sidebar_menu_font_family",
                    "sidebar_menu_font_emphasis",
                    "helpdesk_novo_chamado_bg_color",
                ),
                "classes": ("collapse",),
            },
        ),
        ("Auditoria", {"fields": ("criado_em", "atualizado_em")}),
    )

    @admin.display(boolean=True, description="Ativo")
    def ativo_badge(self, obj: Cliente) -> bool:
        return obj.ativo


@admin.register(Pais)
class PaisAdmin(admin.ModelAdmin):
    list_display = ("id", "nome", "abreviatura")
    search_fields = ("nome", "abreviatura")


@admin.register(UnidadeFederacao)
class UnidadeFederacaoAdmin(admin.ModelAdmin):
    list_display = ("id", "nome", "sigla", "pais")
    list_filter = ("pais",)
    search_fields = ("nome", "sigla")
    raw_id_fields = ("pais",)


@admin.register(Cidade)
class CidadeAdmin(admin.ModelAdmin):
    list_display = ("id", "nome", "uf", "codigo_ibge")
    list_filter = ("uf__pais", "uf")
    search_fields = ("nome", "codigo_ibge")
    raw_id_fields = ("uf",)
