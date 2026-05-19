"""Espelho do ParametroCliente do ambiente-conversys (tabela parametro_parametrocliente)."""

from django.db import models


class ParametroCliente(models.Model):
    cliente = models.ForeignKey(
        "clientes.Cliente",
        on_delete=models.CASCADE,
        related_name="parametros",
    )
    nome = models.CharField(max_length=200)
    descricao = models.TextField(blank=True, null=True)
    valor = models.TextField(blank=True, null=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "parametro_parametrocliente"
        indexes = [
            models.Index(fields=["cliente", "nome"]),
        ]

    def __str__(self) -> str:
        return f"{self.cliente.nome} - {self.nome}"
