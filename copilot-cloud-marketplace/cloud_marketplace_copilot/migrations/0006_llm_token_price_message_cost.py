# Generated manually

from decimal import Decimal

from django.db import migrations, models
from django.utils import timezone


def seed_token_prices(apps, schema_editor):
    LlmTokenPrice = apps.get_model("cloud_marketplace_copilot", "LlmTokenPrice")
    now = timezone.now()
    rows = [
        ("gpt-4o-mini", "GPT-4o mini", Decimal("0.1500"), Decimal("0.6000")),
        ("gpt-4o", "GPT-4o", Decimal("2.5000"), Decimal("10.0000")),
        ("gpt-4", "GPT-4", Decimal("30.0000"), Decimal("60.0000")),
        ("default", "Padrao (fallback)", Decimal("0.1500"), Decimal("0.6000")),
    ]
    for key, name, inp, out in rows:
        if LlmTokenPrice.objects.filter(model_key=key, active=True).exists():
            continue
        LlmTokenPrice.objects.create(
            model_key=key,
            display_name=name,
            input_usd_per_1m=inp,
            output_usd_per_1m=out,
            currency="USD",
            active=True,
            effective_from=now,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("cloud_marketplace_copilot", "0005_copilotsession_external_session_id"),
    ]

    operations = [
        migrations.CreateModel(
            name="LlmTokenPrice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("model_key", models.CharField(db_index=True, help_text="Identificador do modelo (ex. gpt-4o-mini). Use 'default' como fallback.", max_length=128)),
                ("display_name", models.CharField(max_length=200)),
                ("input_usd_per_1m", models.DecimalField(decimal_places=4, help_text="USD por 1M tokens de entrada (prompt).", max_digits=10)),
                ("output_usd_per_1m", models.DecimalField(decimal_places=4, help_text="USD por 1M tokens de saida (completion).", max_digits=10)),
                ("currency", models.CharField(default="USD", max_length=8)),
                ("active", models.BooleanField(default=True)),
                ("effective_from", models.DateTimeField(help_text="Inicio da vigencia desta tabela de preco.")),
                ("effective_until", models.DateTimeField(blank=True, help_text="Fim da vigencia (vazio = sem expiracao).", null=True)),
                ("notes", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "Preco LLM (por 1M tokens)",
                "verbose_name_plural": "Precos LLM (por 1M tokens)",
                "ordering": ("model_key", "-effective_from"),
                "indexes": [models.Index(fields=["model_key", "active", "-effective_from"], name="cloud_marke_model_k_8a1f2d_idx")],
            },
        ),
        migrations.AddField(
            model_name="copilotmessage",
            name="consulted_at",
            field=models.DateTimeField(blank=True, db_index=True, help_text="Data e hora da consulta (turno de chat / chamada LLM).", null=True),
        ),
        migrations.AddField(
            model_name="copilotmessage",
            name="estimated_cost_usd",
            field=models.DecimalField(blank=True, decimal_places=6, help_text="Custo estimado em USD conforme tabela vigente na consulted_at.", max_digits=12, null=True),
        ),
        migrations.RunPython(seed_token_prices, migrations.RunPython.noop),
    ]
