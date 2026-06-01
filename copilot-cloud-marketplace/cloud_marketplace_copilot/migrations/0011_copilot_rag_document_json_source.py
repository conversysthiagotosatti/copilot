from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cloud_marketplace_copilot", "0010_copilot_message_image"),
    ]

    operations = [
        migrations.AddField(
            model_name="copilotragdocument",
            name="source_type",
            field=models.CharField(
                choices=[
                    ("file", "Arquivo (upload)"),
                    ("system_json", "Registro JSON do sistema"),
                ],
                db_index=True,
                default="file",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="copilotragdocument",
            name="source_record_id",
            field=models.CharField(
                blank=True,
                db_index=True,
                default="",
                help_text="ID do registro de origem (deduplicacao de ingest JSON).",
                max_length=128,
            ),
        ),
        migrations.AddField(
            model_name="copilotragdocument",
            name="source_metadata",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text="Metadados do registro de origem (payload auxiliar).",
            ),
        ),
        migrations.AddIndex(
            model_name="copilotragdocument",
            index=models.Index(
                fields=["cliente_id", "modulo", "source_type", "source_record_id"],
                name="idx_rag_doc_json_source",
            ),
        ),
    ]
