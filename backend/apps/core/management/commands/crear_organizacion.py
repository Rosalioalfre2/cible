from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from apps.core.models import Organization, OrganizationDomain
from apps.core.platform_services import crear_organizacion


class Command(BaseCommand):
    help = "Crea una organización con roles, área, tablero, dominio y primer administrador (una transacción)."

    def add_arguments(self, parser):
        parser.add_argument("--nombre", required=True)
        parser.add_argument("--slug", default="")
        parser.add_argument("--nombre-corto", default="")
        parser.add_argument("--dominio", default="", help="Dominio principal (opcional).")
        parser.add_argument("--admin-email", required=True)
        parser.add_argument("--admin-nombre", default="Administrador")
        parser.add_argument("--password", default="", help="Si se omite se genera una temporal.")

    def handle(self, *args, **o):
        if o["slug"] and Organization.objects.filter(slug__iexact=o["slug"]).exists():
            raise CommandError("Ya existe una organización con ese slug.")
        if o["dominio"] and OrganizationDomain.objects.filter(
            dominio__iexact=OrganizationDomain.normalizar_dominio(o["dominio"])
        ).exists():
            raise CommandError("Ese dominio ya está asignado.")
        try:
            org, admin, password = crear_organizacion(
                nombre=o["nombre"],
                slug=o["slug"],
                nombre_corto=o["nombre_corto"],
                dominio=o["dominio"],
                admin_email=o["admin_email"],
                admin_nombre=o["admin_nombre"],
                password=o["password"],
            )
        except (ValueError, ValidationError, IntegrityError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Organización creada: {org.nombre} (slug={org.slug}, id={org.id})"))
        self.stdout.write(f"Administrador: {admin.email}")
        if not o["password"]:
            self.stdout.write(self.style.WARNING(f"Contraseña temporal (no se vuelve a mostrar): {password}"))
