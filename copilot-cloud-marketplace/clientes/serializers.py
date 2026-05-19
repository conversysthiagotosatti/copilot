from rest_framework import serializers

from clientes.models import Cliente


class ClienteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cliente
        fields = (
            "id",
            "nome",
            "documento",
            "email",
            "telefone",
            "ativo",
            "is_prospecto",
            "codigo_integracao",
            "id_softdesk",
            "cidade",
            "endereco",
            "endereco_numero",
            "endereco_compl",
            "bairro",
            "cep",
            "sidebar_menu_bg_color",
            "sidebar_menu_text_color",
            "sidebar_menu_font_family",
            "sidebar_menu_font_emphasis",
            "helpdesk_novo_chamado_bg_color",
            "expense_finance_approver_id",
            "criado_em",
            "atualizado_em",
        )
        read_only_fields = ("criado_em", "atualizado_em")
