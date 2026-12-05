from django.core.management.base import BaseCommand

from apps.core.models import Organization
from apps.crm.models import ActivityType, Board, BoardStage


class Command(BaseCommand):
    help = "Inicializa en PostgreSQL un tablero base, etapas y tipos de actividad para CRM."

    def handle(self, *args, **options):
        orgs = Organization.objects.filter(activo=True)
        if not orgs.exists():
            self.stdout.write(self.style.WARNING("No hay organizaciones activas. Ejecuta seed_permisos primero."))
            return

        for org in orgs:
            board, _ = Board.objects.get_or_create(
                organizacion=org,
                nombre="Seguimiento de Casos",
                defaults={
                    "descripcion": "Tablero principal de atención y seguimiento de solicitudes",
                    "color": "#0d9488",
                    "es_predeterminado": True,
                },
            )
            etapas_base = [
                ("Nueva solicitud", "#64748b", 0, True, False, False, 24),
                ("En análisis", "#2563eb", 1, False, False, False, 48),
                ("En gestión", "#7c3aed", 2, False, False, False, 72),
                ("Resuelto", "#10b981", 3, False, True, False, None),
                ("Cerrado / No aplica", "#ef4444", 4, False, False, True, None),
            ]
            for nombre, color, orden, ini, exito, desc, sla in etapas_base:
                BoardStage.objects.get_or_create(
                    tablero=board,
                    nombre=nombre,
                    defaults={
                        "color": color,
                        "orden": orden,
                        "es_inicial": ini,
                        "es_cierre_exitoso": exito,
                        "es_cierre_descartado": desc,
                        "sla_horas": sla,
                    },
                )

            tipos_actividad = [
                ("Llamada", "phone", "#2563eb", 1, 0),
                ("Mensaje WhatsApp", "message-circle", "#10b981", 1, 1),
                ("Reunión", "users", "#7c3aed", 2, 2),
                ("Seguimiento", "clock", "#f59e0b", 3, 3),
                ("Correo electrónico", "mail", "#0d9488", 2, 4),
            ]
            for nombre, icono, color, dias, orden in tipos_actividad:
                ActivityType.objects.get_or_create(
                    organizacion=org,
                    nombre=nombre,
                    defaults={
                        "icono": icono,
                        "color": color,
                        "dias_defecto": dias,
                        "orden": orden,
                    },
                )

        self.stdout.write(self.style.SUCCESS("Catálogos base de CRM sincronizados en PostgreSQL."))
