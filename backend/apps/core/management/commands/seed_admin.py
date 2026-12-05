import os
import secrets

from django.core.management.base import BaseCommand

from apps.core.models import Organization, Role, User


class Command(BaseCommand):
    help = "Crea o actualiza el usuario administrador inicial."

    def add_arguments(self, parser):
        parser.add_argument("--email", default=os.getenv("INITIAL_ADMIN_EMAIL", "admin@example.org"))
        parser.add_argument("--password", default=os.getenv("INITIAL_ADMIN_PASSWORD", ""))
        parser.add_argument("--nombre", default=os.getenv("INITIAL_ADMIN_NAME", "Administrador General"))

    def handle(self, *args, **options):
        org = Organization.objects.filter(activo=True).order_by("id").first()
        if not org:
            org = Organization.objects.create()
        admin_role = Role.objects.filter(organizacion=org, nombre="Administrador").first()

        email = options["email"].lower().strip()
        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "username": email,
                "nombre_completo": options["nombre"],
                "organizacion": org,
                "rol": admin_role,
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )
        if created:
            password = options["password"] or secrets.token_urlsafe(12)
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Administrador creado: {email}"))
            if not options["password"]:
                self.stdout.write(self.style.WARNING(f"Contraseña generada (guárdala, no se vuelve a mostrar): {password}"))
        else:
            if not user.organizacion_id:
                user.organizacion = org
            if not user.rol_id and admin_role:
                user.rol = admin_role
            user.save()
            self.stdout.write(self.style.WARNING(f"Administrador ya existía: {email}"))
