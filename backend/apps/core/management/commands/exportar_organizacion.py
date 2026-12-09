from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.core.exportacion import exportar_organizacion_zip
from apps.core.models import Organization


class Command(BaseCommand):
    help = "Exporta contactos, conversaciones y mensajes de una organización a un ZIP de CSV."

    def add_arguments(self, parser):
        parser.add_argument("--slug", required=True, help="Slug de la organización.")
        parser.add_argument("--salida", default="", help="Ruta del ZIP (por defecto <slug>.zip).")

    def handle(self, *args, **o):
        org = Organization.objects.filter(slug=o["slug"]).first()
        if org is None:
            raise CommandError("No existe una organización con ese slug.")
        destino = Path(o["salida"] or f"{org.slug}.zip")
        with exportar_organizacion_zip(org) as archivo, destino.open("wb") as out:
            while chunk := archivo.read(1 << 20):
                out.write(chunk)
        self.stdout.write(self.style.SUCCESS(f"Exportación guardada en {destino}"))
