"""Cria ParametroCliente COPILOT_SYSTEM_PROMPT para um ou todos os clientes."""

from django.core.management.base import BaseCommand

from clientes.models import Cliente
from cloud_marketplace_copilot.services.system_prompt import (
    CANONICAL_PARAM_NAME,
    ensure_system_prompt_parametro,
    resolve_system_prompt,
)


class Command(BaseCommand):
    help = (
        f"Garante entrada {CANONICAL_PARAM_NAME} em parametro_parametrocliente "
        "(prompt <SYSTEM> do copilot)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--cliente-id", type=int, help="ID do cliente")
        parser.add_argument("--all", action="store_true", help="Todos os clientes")
        parser.add_argument(
            "--valor",
            type=str,
            default="",
            help="Texto do system prompt (vazio = so cria registro)",
        )
        parser.add_argument(
            "--overwrite",
            action="store_true",
            help="Substitui valor existente",
        )
        parser.add_argument(
            "--show",
            action="store_true",
            help="Mostra prompt resolvido apos criar",
        )

    def handle(self, *args, **options):
        cliente_id = options.get("cliente_id")
        all_clients = options.get("all")
        valor = options.get("valor") or ""
        overwrite = options.get("overwrite")

        if not cliente_id and not all_clients:
            self.stderr.write("Informe --cliente-id N ou --all")
            return

        ids: list[int] = []
        if all_clients:
            ids = list(Cliente.objects.values_list("id", flat=True))
        else:
            ids = [int(cliente_id)]

        for cid in ids:
            ok, msg = ensure_system_prompt_parametro(
                cid,
                valor=valor if valor or overwrite else None,
                overwrite=overwrite,
            )
            self.stdout.write(f"cliente={cid}: {msg} ({'ok' if ok else 'skip'})")
            if options.get("show"):
                resolved = resolve_system_prompt(cid)
                preview = resolved[:200] + ("…" if len(resolved) > 200 else "")
                self.stdout.write(f"  resolvido: {preview}")
