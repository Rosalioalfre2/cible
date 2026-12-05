import os
import secrets

from django.core.management.base import BaseCommand

from apps.core.models import Organization, Role, User


class Command(BaseCommand):
    help = "Crea o actualiza el usuario administrador inicial (de organización o de plataforma)."

    def add_arguments(self, parser):
        parser.add_argument("--email", default=os.getenv("INITIAL_ADMIN_EMAIL", "admin@example.org"))
        parser.add_argument("--password", default=os.getenv("INITIAL_ADMIN_PASSWORD", ""))
        parser.add_argument("--nombre", default=os.getenv("INITIAL_ADMIN_NAME", "Administrador General"))
        parser.add_argument(
            "--organizacion",
            default="",
            help="Slug o ID de la organización destino (si se omite usa la primera activa).",
        )
        parser.add_argument(
            "--plataforma",
            action="store_true",
            default=False,
            help="Crea/actualiza un administrador de plataforma (organizacion=NULL, is_staff=True).",
        )

    def _resolve_org(self, identificador: str) -> Organization:
        ident = (identificador or "").strip()
        if ident:
            if ident.isdigit():
                org = Organization.objects.filter(pk=int(ident)).first()
            else:
                org = Organization.objects.filter(slug__iexact=ident).first()
            if not org:
                raise ValueError(f"Organización no encontrada: {ident}")
            return org
        org = Organization.objects.filter(estado=Organization.Estado.ACTIVA).order_by("id").first()
        if not org:
            org = Organization.objects.create()
        return org

    def handle(self, *args, **options):
        email = options["email"].lower().strip()
        es_plataforma = bool(options["plataforma"])

        if es_plataforma:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "username": email,
                    "nombre_completo": options["nombre"],
                    "organizacion": None,
                    "rol": None,
                    "is_staff": True,
                    "is_superuser": True,
                    "is_active": True,
                },
            )
            if created:
                password = options["password"] or secrets.token_urlsafe(12)
                user.set_password(password)
                user.save()
                self.stdout.write(self.style.SUCCESS(f"Administrador de plataforma creado: {email}"))
                if not options["password"]:
                    self.stdout.write(
                        self.style.WARNING(
                            f"Contraseña generada (guárdala, no se vuelve a mostrar): {password}"
                        )
                    )
            else:
                self.stdout.write(
                    self.style.WARNING(f"Administrador de plataforma ya existía: {email}")
                )
            return

        org = self._resolve_org(options.get("organizacion", ""))
        admin_role = Role.objects.filter(organizacion=org, nombre="Administrador").first()

        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "username": email,
                "nombre_completo": options["nombre"],
                "organizacion": org,
                "rol": admin_role,
                "is_staff": False,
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
                self.stdout.write(
                    self.style.WARNING(
                        f"Contraseña generada (guárdala, no se vuelve a mostrar): {password}"
                    )
                )
        else:
            if user.es_admin_plataforma:
                self.stdout.write(
                    self.style.WARNING(
                        f"El usuario {email} es administrador de plataforma; no se sobrescribe su organización."
                    )
                )
                return
            if not user.rol_id and admin_role:
                user.rol = admin_role
            if user.is_staff:
                user.is_staff = False
            user.save()
            self.stdout.write(self.style.WARNING(f"Administrador ya existía: {email}"))
