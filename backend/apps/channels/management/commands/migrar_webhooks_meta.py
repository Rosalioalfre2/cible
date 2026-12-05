import secrets

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.channels.models import Channel

META_TYPES = (
    Channel.TipoCanal.WHATSAPP_CLOUD,
    Channel.TipoCanal.INSTAGRAM,
    Channel.TipoCanal.MESSENGER,
)


class Command(BaseCommand):
    help = (
        "Garantiza que todos los canales Meta tengan `webhook_public_token` y muestra "
        "las URLs tokenizadas para migrar desde /api/channels/webhooks/meta/."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--base-url",
            default=getattr(settings, "PUBLIC_BASE_URL", ""),
            help="URL pública base del backend (ej. https://api.ejemplo.org).",
        )

    def handle(self, *args, **options):
        base_url = (options.get("base_url") or "").rstrip("/")
        canales = (
            Channel.objects.unscoped()
            .filter(tipo__in=META_TYPES)
            .select_related("organizacion")
            .order_by("organizacion_id", "id")
        )
        generados = 0
        total = 0
        for ch in canales:
            total += 1
            if not ch.webhook_public_token:
                ch.webhook_public_token = secrets.token_hex(16)
                ch.save(update_fields=["webhook_public_token"])
                generados += 1
            path = f"/api/channels/webhooks/meta/{ch.webhook_public_token}/"
            url = f"{base_url}{path}" if base_url else path
            self.stdout.write(
                f"[org={ch.organizacion.slug} canal={ch.id} tipo={ch.tipo}] {url}"
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Canales Meta revisados: {total}. Tokens generados: {generados}. "
                "Actualiza la URL de callback en Meta Developers y desactiva "
                "META_WEBHOOK_ALLOW_LEGACY_SINGLE_ORG."
            )
        )
