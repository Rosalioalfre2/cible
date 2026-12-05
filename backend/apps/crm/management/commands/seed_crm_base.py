from django.core.management.base import BaseCommand

from apps.core.models import Organization
from apps.crm.bootstrap import sembrar_tablero_base


class Command(BaseCommand):
    help = "Inicializa en PostgreSQL un tablero base, etapas y tipos de actividad para CRM."

    def handle(self, *args, **options):
        orgs = Organization.objects.filter(estado=Organization.Estado.ACTIVA)
        if not orgs.exists():
            self.stdout.write(self.style.WARNING("No hay organizaciones activas. Ejecuta seed_permisos primero."))
            return

        for org in orgs:
            sembrar_tablero_base(org)

        self.stdout.write(self.style.SUCCESS("Catálogos base de CRM sincronizados en PostgreSQL."))
