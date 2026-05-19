# Generated manually

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("cloud_marketplace_copilot", "0009_message_llm_context_rag_preview"),
    ]

    operations = [
        migrations.CreateModel(
            name="CopilotMessageImage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "image",
                    models.ImageField(
                        upload_to="copilot/messages/%Y/%m/",
                        help_text="Imagem colada/anexada pelo usuario.",
                    ),
                ),
                ("original_filename", models.CharField(blank=True, default="", max_length=255)),
                ("mime_type", models.CharField(blank=True, default="", max_length=64)),
                ("pertinent", models.BooleanField(default=False)),
                ("relevance_score", models.FloatField(blank=True, null=True)),
                ("validation_reason", models.TextField(blank=True, default="")),
                ("vision_summary", models.TextField(blank=True, default="")),
                ("rejected", models.BooleanField(default=False)),
                ("reject_reason", models.CharField(blank=True, default="", max_length=512)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "message",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="images",
                        to="cloud_marketplace_copilot.copilotmessage",
                    ),
                ),
            ],
            options={
                "ordering": ("created_at", "id"),
            },
        ),
    ]
