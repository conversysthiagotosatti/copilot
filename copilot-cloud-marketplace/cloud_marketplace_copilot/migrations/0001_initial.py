# Generated manually for copilot-cloud-marketplace

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="CopilotTenantConfig",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cliente_id", models.PositiveIntegerField(db_index=True, unique=True)),
                (
                    "module",
                    models.CharField(
                        choices=[("cloud", "Cloud"), ("marketplace", "Marketplace"), ("both", "Cloud + Marketplace")],
                        default="both",
                        max_length=20,
                    ),
                ),
                ("enabled", models.BooleanField(default=True)),
                ("system_prompt", models.TextField(blank=True, default="")),
                ("tools_enabled", models.JSONField(blank=True, default=list)),
                ("max_tokens", models.PositiveIntegerField(default=1024)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "Configuracao do copilot", "verbose_name_plural": "Configuracoes do copilot"},
        ),
        migrations.CreateModel(
            name="CopilotSession",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cliente_id", models.PositiveIntegerField(db_index=True)),
                ("user_id", models.PositiveIntegerField(blank=True, db_index=True, null=True)),
                (
                    "module",
                    models.CharField(
                        choices=[("cloud", "Cloud"), ("marketplace", "Marketplace"), ("both", "Cloud + Marketplace")],
                        default="both",
                        max_length=20,
                    ),
                ),
                ("title", models.CharField(blank=True, default="", max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ("-updated_at",)},
        ),
        migrations.CreateModel(
            name="CopilotMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "role",
                    models.CharField(
                        choices=[
                            ("user", "User"),
                            ("assistant", "Assistant"),
                            ("system", "System"),
                            ("tool", "Tool"),
                        ],
                        max_length=16,
                    ),
                ),
                ("content", models.TextField()),
                ("tokens", models.PositiveIntegerField(blank=True, null=True)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "session",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="messages",
                        to="cloud_marketplace_copilot.copilotsession",
                    ),
                ),
            ],
            options={"ordering": ("created_at",)},
        ),
        migrations.CreateModel(
            name="CopilotTrace",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cliente_id", models.PositiveIntegerField(blank=True, db_index=True, null=True)),
                ("endpoint", models.CharField(max_length=128)),
                ("intent", models.CharField(blank=True, default="", max_length=64)),
                ("status_code", models.PositiveSmallIntegerField(default=200)),
                ("latency_ms", models.PositiveIntegerField(default=0)),
                ("request_meta", models.JSONField(blank=True, default=dict)),
                ("response_meta", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "session",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="traces",
                        to="cloud_marketplace_copilot.copilotsession",
                    ),
                ),
            ],
            options={"ordering": ("-created_at",)},
        ),
        migrations.CreateModel(
            name="CopilotAuditLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cliente_id", models.PositiveIntegerField(blank=True, db_index=True, null=True)),
                ("source", models.CharField(default="copilot", max_length=64)),
                (
                    "level",
                    models.CharField(
                        choices=[
                            ("debug", "Debug"),
                            ("info", "Info"),
                            ("warning", "Warning"),
                            ("error", "Error"),
                        ],
                        default="info",
                        max_length=16,
                    ),
                ),
                ("message", models.TextField()),
                ("extra", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ("-created_at",)},
        ),
        migrations.AddIndex(
            model_name="copilotsession",
            index=models.Index(fields=["cliente_id", "-updated_at"], name="cloud_marke_cliente_0a8f0d_idx"),
        ),
        migrations.AddIndex(
            model_name="copilottrace",
            index=models.Index(fields=["cliente_id", "-created_at"], name="cloud_marke_cliente_9c2b1a_idx"),
        ),
    ]
