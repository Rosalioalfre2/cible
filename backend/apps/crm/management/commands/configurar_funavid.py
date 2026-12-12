from django.core.management.base import BaseCommand, CommandError

from apps.core.models import Organization
from apps.crm.plantilla_funavid import sembrar_plantilla_funavid


class Command(BaseCommand):
    help = (
        "Crea los tableros de FUNAVID (Donaciones Navidad 2026, Convenios y alianzas, "
        "Proyectos y convocatorias, Voluntariado) y los campos de verificación de aliados. "
        "Se puede ejecutar varias veces sin duplicar."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--org",
            default="",
            help="Slug de la organización. Si se omite, se aplica a todas las organizaciones activas.",
        )

    def handle(self, *args, **options):
        orgs = Organization.objects.filter(estado=Organization.Estado.ACTIVA)
        if options["org"]:
            orgs = orgs.filter(slug__iexact=options["org"])
            if not orgs.exists():
                raise CommandError(f"No existe una organización activa con slug '{options['org']}'.")
        if not orgs.exists():
            raise CommandError("No hay organizaciones activas. Ejecuta seed_permisos o crear_organizacion primero.")

        for org in orgs:
            creado = sembrar_plantilla_funavid(org)
            self.stdout.write(
                self.style.SUCCESS(
                    f"{org.nombre}: {creado['tableros']} tableros, {creado['etapas']} etapas y "
                    f"{creado['campos']} campos nuevos."
                )
            )
