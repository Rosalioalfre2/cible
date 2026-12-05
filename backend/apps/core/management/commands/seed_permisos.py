from django.core.management.base import BaseCommand

from apps.core.models import Organization, OrganizationDomain
from apps.core.org_bootstrap import sembrar_areas, sembrar_permisos, sembrar_roles
from apps.core.permissions_catalog import PERMISOS_CATALOGO


class Command(BaseCommand):
    help = "Sincroniza permisos (modulo:entidad:accion), organización inicial, roles base y áreas."

    def handle(self, *args, **options):
        creados = sembrar_permisos()

        org, _ = Organization.objects.get_or_create(
            id=1,
            defaults={
                "nombre": "Mi Organización",
                "slug": "mi-organizacion",
                "nombre_corto": "Cible",
                "eslogan": "Plataforma de Comunicación y Gestión de Redes Sociales",
                "color_primario": "#0d9488",
                "color_secundario": "#2563eb",
                "estado": Organization.Estado.ACTIVA,
            },
        )
        if (
            not org.dominios.exists()
            and not OrganizationDomain.objects.filter(dominio="localhost").exists()
        ):
            OrganizationDomain.objects.create(
                organizacion=org,
                dominio="localhost",
                es_principal=True,
            )

        sembrar_roles(org)
        sembrar_areas(org)

        self.stdout.write(
            self.style.SUCCESS(
                f"Permisos sincronizados ({len(PERMISOS_CATALOGO)} total, {creados} nuevos) y roles base listos."
            )
        )
