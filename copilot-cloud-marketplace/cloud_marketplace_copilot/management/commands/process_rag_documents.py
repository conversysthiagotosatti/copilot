"""Processa documentos CopilotRagDocument pendentes ou com falha."""

from django.core.management.base import BaseCommand

from cloud_marketplace_copilot.models import CopilotRagDocument
from cloud_marketplace_copilot.services.rag_document import process_rag_document


class Command(BaseCommand):
    help = "Envia documentos de arquivo (PDF, Office, CSV, etc.) para o RAG via cloud-copilot."

    def add_arguments(self, parser):
        parser.add_argument("--cliente-id", type=int, default=None)
        parser.add_argument("--force", action="store_true", help="Reindexar mesmo se ja indexado")
        parser.add_argument(
            "--all",
            action="store_true",
            help="Incluir documentos ja indexados (use com --force)",
        )

    def handle(self, *args, **options):
        qs = CopilotRagDocument.objects.filter(ativo=True).exclude(arquivo="")
        if options.get("cliente_id"):
            qs = qs.filter(cliente_id=options["cliente_id"])
        if not options.get("all") and not options.get("force"):
            qs = qs.filter(
                status__in=[
                    CopilotRagDocument.Status.PENDING,
                    CopilotRagDocument.Status.FAILED,
                ]
            )
        rows = list(qs.order_by("id"))
        if not rows:
            self.stdout.write("Nenhum documento para processar.")
            return

        ok = 0
        for doc in rows:
            process_rag_document(doc, force=options.get("force", False))
            if doc.status == CopilotRagDocument.Status.INDEXED:
                ok += 1
                self.stdout.write(
                    self.style.SUCCESS(
                        f"OK id={doc.pk} chunks={doc.chunks_count} chars={doc.extracted_chars}"
                    )
                )
            else:
                self.stderr.write(f"Falha id={doc.pk}: {doc.error_message[:200]}")
        self.stdout.write(self.style.SUCCESS(f"Concluido: {ok}/{len(rows)} indexados."))
