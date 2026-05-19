# Generated manually for CopilotRagDocument

from django.db import migrations, models

import cloud_marketplace_copilot.models


class Migration(migrations.Migration):

    dependencies = [
        ("cloud_marketplace_copilot", "0007_finetuning"),
    ]

    operations = [
        migrations.CreateModel(
            name="CopilotRagDocument",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cliente_id", models.PositiveIntegerField(blank=True, db_index=True, help_text="Em branco: documento global (todos os clientes).", null=True)),
                (
                    "modulo",
                    models.CharField(
                        choices=[("cloud", "Cloud"), ("marketplace", "Marketplace"), ("both", "Cloud + Marketplace")],
                        db_index=True,
                        default="both",
                        max_length=20,
                    ),
                ),
                ("titulo", models.CharField(max_length=255)),
                ("arquivo", models.FileField(upload_to=cloud_marketplace_copilot.models.copilot_rag_document_upload_to)),
                (
                    "collection",
                    models.SlugField(
                        blank=True,
                        default="",
                        help_text="Colecao Qdrant (vazio = docs-{modulo}).",
                        max_length=120,
                    ),
                ),
                (
                    "chunk_strategy",
                    models.CharField(default="auto", help_text="auto | semantic | context | fixed", max_length=16),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Aguardando processamento"),
                            ("processing", "Processando"),
                            ("indexed", "Indexado no RAG"),
                            ("failed", "Falha"),
                            ("purged", "Removido do RAG"),
                        ],
                        db_index=True,
                        default="pending",
                        max_length=16,
                    ),
                ),
                (
                    "rag_document_id",
                    models.CharField(
                        blank=True,
                        db_index=True,
                        default="",
                        help_text="ID enviado ao cloud-copilot (purge/ingest).",
                        max_length=128,
                    ),
                ),
                ("chunks_count", models.PositiveIntegerField(default=0)),
                ("extracted_chars", models.PositiveIntegerField(default=0)),
                ("vector_backend", models.CharField(blank=True, default="", max_length=32)),
                ("error_message", models.TextField(blank=True, default="")),
                ("ativo", models.BooleanField(default=True, help_text="Desmarque para remover do RAG.")),
                (
                    "processar_ao_salvar",
                    models.BooleanField(default=True, help_text="Envia automaticamente para o RAG ao salvar no admin."),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "Documento RAG (arquivo)",
                "verbose_name_plural": "Documentos RAG (arquivos)",
                "ordering": ("-updated_at",),
                "indexes": [
                    models.Index(fields=["status", "ativo"], name="cloud_marke_status_8a1f2d_idx"),
                    models.Index(fields=["cliente_id", "modulo"], name="cloud_marke_cliente_4c9e1a_idx"),
                ],
            },
        ),
    ]
