from django.core.management.base import BaseCommand

from apps.core.models import Department, Organization, PermissionCode, Role
from apps.core.permissions_catalog import PERMISOS_CATALOGO, ROLES_BASE


class Command(BaseCommand):
    help = "Sincroniza permisos (modulo:entidad:accion), organización inicial, roles base y áreas."

    def handle(self, *args, **options):
        creados = 0
        for codigo, descripcion in PERMISOS_CATALOGO:
            modulo, entidad, accion = codigo.split(":", 2)
            _, created = PermissionCode.objects.update_or_create(
                codigo=codigo,
                defaults={
                    "modulo": modulo,
                    "entidad": entidad,
                    "accion": accion,
                    "descripcion": descripcion,
                },
            )
            if created:
                creados += 1

        org, _ = Organization.objects.get_or_create(
            id=1,
            defaults={
                "nombre": "Mi Organización",
                "nombre_corto": "Cible",
                "eslogan": "Plataforma de Comunicación y Gestión de Redes Sociales",
                "color_primario": "#0d9488",
                "color_secundario": "#2563eb",
            },
        )

        permisos_by_code = {p.codigo: p for p in PermissionCode.objects.all()}
        for nombre_rol, cfg in ROLES_BASE.items():
            rol, _ = Role.objects.update_or_create(
                organizacion=org,
                nombre=nombre_rol,
                defaults={
                    "descripcion": cfg["descripcion"],
                    "es_sistema": True,
                },
            )
            rol.permisos.set(
                [permisos_by_code[c] for c in cfg["permisos"] if c in permisos_by_code]
            )

        areas_base = [
            ("Comunicaciones", "Gestión de redes sociales, difusión y campañas informativas", "#0d9488"),
            ("Atención Comunitaria", "Respuesta directa a consultas por WhatsApp, Instagram y Facebook", "#2563eb"),
            ("Programas y Voluntariado", "Orientación sobre actividades, talleres y voluntariado", "#7c3aed"),
        ]
        for nombre, desc, color in areas_base:
            Department.objects.get_or_create(
                organizacion=org,
                nombre=nombre,
                defaults={"descripcion": desc, "color": color},
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Permisos sincronizados ({len(PERMISOS_CATALOGO)} total, {creados} nuevos) y roles base listos."
            )
        )
