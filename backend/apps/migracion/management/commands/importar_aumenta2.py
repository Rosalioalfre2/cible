import json

from django.core.management.base import BaseCommand, CommandError

from apps.core.models import Organization, User
from apps.migracion.services import importar_aumenta2


class Command(BaseCommand):
    help = "Importa contactos, embudos y reglas exportados de Aumenta2 AI (CSV/Excel). Por defecto dry-run."

    def add_arguments(self, p):
        p.add_argument("--org-id", type=int, required=True)
        p.add_argument("--usuario-email", required=True, help="Usuario que queda como autor de la importación")
        p.add_argument("--contactos")
        p.add_argument("--embudos")
        p.add_argument("--reglas")
        p.add_argument("--aplicar", action="store_true", help="Confirma los cambios (sin esto es dry-run)")

    def handle(self, *a, **o):
        try:
            org = Organization.objects.get(pk=o["org_id"])
            user = User.objects.get(email=o["usuario_email"], organizacion=org)
        except (Organization.DoesNotExist, User.DoesNotExist) as exc:
            raise CommandError(str(exc)) from exc
        archivos = {k: open(o[k], "rb") for k in ("contactos", "embudos", "reglas") if o[k]}
        if not archivos:
            raise CommandError("Indica --contactos, --embudos o --reglas.")
        try:
            informe = importar_aumenta2(
                organizacion=org, usuario=user, dry_run=not o["aplicar"], **archivos
            )
        finally:
            for f in archivos.values():
                f.close()
        self.stdout.write(json.dumps(informe, ensure_ascii=False, indent=2, default=str))
