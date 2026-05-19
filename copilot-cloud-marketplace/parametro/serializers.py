from rest_framework import serializers

from parametro.models import ParametroCliente


class ParametroClienteSerializer(serializers.ModelSerializer):
    cliente_nome = serializers.CharField(source="cliente.nome", read_only=True)

    class Meta:
        model = ParametroCliente
        fields = (
            "id",
            "cliente",
            "cliente_nome",
            "nome",
            "descricao",
            "valor",
            "criado_em",
            "atualizado_em",
        )
        read_only_fields = ("criado_em", "atualizado_em")
