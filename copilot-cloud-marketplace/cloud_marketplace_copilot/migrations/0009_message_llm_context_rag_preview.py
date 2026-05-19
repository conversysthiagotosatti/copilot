from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cloud_marketplace_copilot", "0008_copilot_rag_document"),
    ]

    operations = [
        migrations.AddField(
            model_name="copilotmessage",
            name="llm_context",
            field=models.TextField(
                blank=True,
                default="",
                help_text="Prompt completo enviado ao LLM neste turno (quando aplicavel).",
            ),
        ),
        migrations.AddField(
            model_name="copilotragdocument",
            name="rag_chunks_preview",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text="Amostra dos chunks indexados (retorno do ingest).",
            ),
        ),
    ]
