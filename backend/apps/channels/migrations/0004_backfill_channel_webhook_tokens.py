import secrets

from django.db import migrations


def backfill_webhook_tokens(apps, schema_editor):
    Channel = apps.get_model("channels", "Channel")
    for ch in Channel.objects.filter(webhook_public_token=""):
        ch.webhook_public_token = secrets.token_hex(16)
        ch.save(update_fields=["webhook_public_token"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("channels", "0003_channel_uniq_channel_tipo_external_id_non_empty"),
    ]

    operations = [
        migrations.RunPython(backfill_webhook_tokens, reverse_code=noop_reverse),
    ]
