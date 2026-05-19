# Generated manually for fine-tuning support

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("cloud_marketplace_copilot", "0006_llm_token_price_message_cost"),
    ]

    operations = [
        migrations.AddField(
            model_name="copilottenantconfig",
            name="fine_tuned_model",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Modelo OpenAI fine-tuned ativo (ex. ft:gpt-4o-mini:org:xxx). Vazio = modelo padrao.",
                max_length=128,
            ),
        ),
        migrations.CreateModel(
            name="CopilotFineTuneExample",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cliente_id", models.PositiveIntegerField(db_index=True)),
                ("user_prompt", models.TextField()),
                ("ideal_assistant", models.TextField()),
                ("system_prompt", models.TextField(blank=True, default="")),
                (
                    "source",
                    models.CharField(
                        choices=[
                            ("feedback", "Feedback do usuario"),
                            ("correction", "Correcao manual"),
                            ("chat_mined", "Extraido do historico"),
                        ],
                        default="feedback",
                        max_length=20,
                    ),
                ),
                (
                    "rating",
                    models.SmallIntegerField(
                        blank=True,
                        help_text="1-5; exemplos com rating>=4 ou approved=True entram no dataset.",
                        null=True,
                    ),
                ),
                ("approved", models.BooleanField(db_index=True, default=False)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "session",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="finetune_examples",
                        to="cloud_marketplace_copilot.copilotsession",
                    ),
                ),
            ],
            options={
                "verbose_name": "Exemplo fine-tuning",
                "verbose_name_plural": "Exemplos fine-tuning",
                "ordering": ("-created_at",),
            },
        ),
        migrations.CreateModel(
            name="CopilotFineTuneJob",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cliente_id", models.PositiveIntegerField(db_index=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pendente"),
                            ("uploading", "Enviando dataset"),
                            ("queued", "Na fila OpenAI"),
                            ("running", "Em execucao"),
                            ("succeeded", "Concluido"),
                            ("failed", "Falhou"),
                            ("cancelled", "Cancelado"),
                        ],
                        db_index=True,
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("base_model", models.CharField(default="gpt-4o-mini-2024-07-18", max_length=128)),
                ("fine_tuned_model", models.CharField(blank=True, default="", max_length=256)),
                ("openai_job_id", models.CharField(blank=True, db_index=True, default="", max_length=128)),
                ("training_file_id", models.CharField(blank=True, default="", max_length=128)),
                ("examples_count", models.PositiveIntegerField(default=0)),
                ("error_message", models.TextField(blank=True, default="")),
                ("hyperparameters", models.JSONField(blank=True, default=dict)),
                ("metadata", models.JSONField(default=dict, blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "verbose_name": "Job fine-tuning",
                "verbose_name_plural": "Jobs fine-tuning",
                "ordering": ("-created_at",),
            },
        ),
        migrations.AddIndex(
            model_name="copilotfinetuneexample",
            index=models.Index(fields=["cliente_id", "approved", "-created_at"], name="cloud_marke_cliente_8f2a1c_idx"),
        ),
    ]
