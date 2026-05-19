"""Espelho do app clientes do ambiente-conversys (tabelas clientes_*)."""

from django.db import models


class Pais(models.Model):
    nome = models.CharField(max_length=100)
    abreviatura = models.CharField(max_length=3)

    class Meta:
        db_table = "clientes_pais"

    def __str__(self) -> str:
        return self.nome


class UnidadeFederacao(models.Model):
    pais = models.ForeignKey(Pais, on_delete=models.CASCADE, related_name="UF")
    nome = models.CharField(max_length=30)
    sigla = models.CharField(max_length=3)

    class Meta:
        db_table = "clientes_unidadefederacao"

    def __str__(self) -> str:
        return self.nome


class Cidade(models.Model):
    nome = models.CharField(max_length=200)
    uf = models.ForeignKey(
        UnidadeFederacao,
        on_delete=models.CASCADE,
        related_name="UnidadeFederacao",
    )
    codigo_ibge = models.CharField(max_length=10, blank=True, null=True)
    codigo_aeroporto = models.CharField(max_length=5, blank=True, null=True)

    class Meta:
        db_table = "clientes_cidade"

    def __str__(self) -> str:
        return self.nome


class Cliente(models.Model):
    nome = models.CharField(max_length=200)
    documento = models.CharField(max_length=30, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    telefone = models.CharField(max_length=30, blank=True, null=True)
    ativo = models.BooleanField(default=True)
    is_prospecto = models.BooleanField(default=True)

    logotipo = models.ImageField(upload_to="clientes/logotipos/", blank=True, null=True)
    logotipo_menu_url = models.CharField(max_length=500, blank=True, default="")
    logotipo_frame_url = models.CharField(max_length=500, blank=True, default="")
    logotipo_menu = models.ImageField(upload_to="clientes/logotipos/menu/", blank=True, null=True)
    logotipo_frame = models.ImageField(upload_to="clientes/logotipos/frame/", blank=True, null=True)

    codigo_integracao = models.CharField(max_length=20, null=True, blank=True)
    id_softdesk = models.IntegerField(null=True, blank=True, unique=True, db_index=True)

    cidade = models.ForeignKey(
        Cidade,
        on_delete=models.CASCADE,
        related_name="Cidade",
        null=True,
        blank=True,
    )
    endereco = models.CharField(max_length=100, null=True, blank=True)
    endereco_numero = models.CharField(max_length=10, null=True, blank=True)
    endereco_compl = models.CharField(max_length=10, null=True, blank=True)
    bairro = models.CharField(max_length=30, null=True, blank=True)
    cep = models.CharField(max_length=100, null=True, blank=True)

    sidebar_menu_bg_color = models.CharField(max_length=16, blank=True, default="")
    sidebar_menu_text_color = models.CharField(max_length=16, blank=True, default="")
    sidebar_menu_font_family = models.CharField(max_length=200, blank=True, default="")
    sidebar_menu_font_emphasis = models.CharField(max_length=16, blank=True, default="normal")
    helpdesk_novo_chamado_bg_color = models.CharField(max_length=16, blank=True, default="")

    # FK para accounts.User no monolito; aqui apenas o id da coluna
    expense_finance_approver_id = models.IntegerField(null=True, blank=True, db_column="expense_finance_approver_id")

    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "clientes_cliente"

    def __str__(self) -> str:
        return self.nome
