# Generated manually

from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ("cloud_marketplace_copilot", "0004_copilot_contexto_texto"),
    ]

    operations = [
        migrations.AddField(
            model_name="copilotsession",
            name="external_session_id",
            field=models.CharField(
                blank=True,
                db_index=True,
                default="",
                help_text="ID de sessao do cliente (ex. session_id do FastAPI / playground).",
                max_length=256,
            ),
        ),
        migrations.AddIndex(
            model_name="copilotsession",
            index=models.Index(
                fields=["cliente_id", "external_session_id"],
                name="cloud_marke_cliente_ext_sess_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="copilotsession",
            constraint=models.UniqueConstraint(
                condition=~Q(external_session_id=""),
                fields=("cliente_id", "external_session_id"),
                name="uniq_copilot_session_cliente_external",
            ),
        ),
    ]
