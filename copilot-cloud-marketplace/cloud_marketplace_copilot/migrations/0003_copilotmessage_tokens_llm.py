# Generated manually

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cloud_marketplace_copilot", "0002_rename_cloud_marke_cliente_0a8f0d_idx_cloud_marke_cliente_e7e446_idx_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="copilotmessage",
            name="prompt_tokens",
            field=models.PositiveIntegerField(
                blank=True,
                help_text="Tokens de entrada na chamada ao LLM (apenas assistant/OpenAI).",
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="copilotmessage",
            name="completion_tokens",
            field=models.PositiveIntegerField(
                blank=True,
                help_text="Tokens de saida na chamada ao LLM (apenas assistant/OpenAI).",
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="copilotmessage",
            name="llm_model",
            field=models.CharField(
                blank=True,
                db_index=True,
                default="",
                help_text="Modelo LLM (ex. gpt-4o-mini) ou motor rules/conversys_cloud_engine.",
                max_length=128,
            ),
        ),
        migrations.AlterField(
            model_name="copilotmessage",
            name="tokens",
            field=models.PositiveIntegerField(
                blank=True,
                help_text="Total de tokens (resposta LLM) ou estimativa grosseira (mensagem usuario).",
                null=True,
            ),
        ),
    ]
