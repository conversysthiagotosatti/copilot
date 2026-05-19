"""
Importa clientes/parametros do monolito (sync_source) para o banco da aplicacao (default).

Banco da aplicacao: COPILOT_DB_NAME = copilot_cloud_marketplace (settings DATABASES['default']).
Origem da importacao (opcional): SYNC_SOURCE_DATABASE_URL apontando para historico_clientes.
"""

from django.core.management.base import BaseCommand
from django.conf import settings
from django.db import connections, transaction

from clientes.models import Cidade, Cliente, Pais, UnidadeFederacao
from parametro.models import ParametroCliente


class Command(BaseCommand):
    help = (
        "Copia clientes_* e parametro_parametrocliente da origem (sync_source) "
        "para copilot_cloud_marketplace (default)."
    )

    def handle(self, *args, **options):
        source_alias = "sync_source"
        if source_alias not in connections.databases:
            self.stderr.write(
                self.style.ERROR(
                    "Origem de sync nao configurada.\n"
                    "O banco da aplicacao e COPILOT_DB_NAME=copilot_cloud_marketplace (default).\n"
                    "Para importar do monolito, no .env defina:\n"
                    "  SYNC_SOURCE_DATABASE_URL=postgresql://postgres:123@127.0.0.1:5432/historico_clientes\n"
                    "Se os dados ja estao em copilot_cloud_marketplace, este comando nao e necessario."
                )
            )
            return

        dest_name = settings.DATABASES["default"]["NAME"]
        src_name = settings.DATABASES[source_alias]["NAME"]
        self.stdout.write(f"Origem: {src_name} -> destino: {dest_name}")

        src = connections[source_alias]

        def fetch_all(sql: str) -> list[dict]:
            with src.cursor() as cur:
                cur.execute(sql)
                cols = [c[0] for c in cur.description]
                return [dict(zip(cols, row)) for row in cur.fetchall()]

        paises = fetch_all("SELECT id, nome, abreviatura FROM clientes_pais ORDER BY id")
        ufs = fetch_all(
            "SELECT id, nome, sigla, pais_id FROM clientes_unidadefederacao ORDER BY id"
        )
        cidades = fetch_all(
            "SELECT id, nome, codigo_ibge, codigo_aeroporto, uf_id FROM clientes_cidade ORDER BY id"
        )
        clientes_rows = fetch_all(
            """
            SELECT id, nome, documento, email, telefone, ativo, is_prospecto,
                   logotipo, logotipo_menu_url, logotipo_frame_url,
                   logotipo_menu, logotipo_frame, codigo_integracao, id_softdesk,
                   cidade_id, endereco, endereco_numero, endereco_compl, bairro, cep,
                   sidebar_menu_bg_color, sidebar_menu_text_color,
                   sidebar_menu_font_family, sidebar_menu_font_emphasis,
                   helpdesk_novo_chamado_bg_color, expense_finance_approver_id,
                   criado_em, atualizado_em
            FROM clientes_cliente ORDER BY id
            """
        )
        param_rows = fetch_all(
            """
            SELECT id, cliente_id, nome, descricao, valor, criado_em, atualizado_em
            FROM parametro_parametrocliente ORDER BY id
            """
        )

        with transaction.atomic(using="default"):
            for row in paises:
                pk = row.pop("id")
                Pais.objects.update_or_create(id=pk, defaults=row)

            for row in ufs:
                pk = row.pop("id")
                pais_id = row.pop("pais_id")
                UnidadeFederacao.objects.update_or_create(
                    id=pk, defaults={**row, "pais_id": pais_id}
                )

            for row in cidades:
                pk = row.pop("id")
                uf_id = row.pop("uf_id")
                Cidade.objects.update_or_create(id=pk, defaults={**row, "uf_id": uf_id})

            for row in clientes_rows:
                pk = row.pop("id")
                Cliente.objects.update_or_create(id=pk, defaults=row)

            for row in param_rows:
                pk = row.pop("id")
                ParametroCliente.objects.update_or_create(id=pk, defaults=row)

        self.stdout.write(
            self.style.SUCCESS(
                f"Gravado em {dest_name}: {len(paises)} paises, {len(ufs)} UFs, {len(cidades)} cidades, "
                f"{len(clientes_rows)} clientes, {len(param_rows)} parametros-cliente."
            )
        )
