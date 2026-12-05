from django.conf import settings
from procrastinate.contrib.django import app

from apps.channels.email import sync_email_account
from apps.channels.models import EmailAccount
from apps.core.models import Organization
from apps.core.tenancy import org_context


@app.task(name="channels.sincronizar_cuenta_correo", queue="canales")
def sincronizar_cuenta_correo_task(account_id: int) -> dict:
    """Sincroniza una cuenta de correo específica (IMAP UID FETCH / Gmail / Graph)."""
    account = (
        EmailAccount.objects.unscoped()
        .select_related("canal", "organizacion")
        .filter(
            pk=account_id,
            activo=True,
            canal__activo=True,
            organizacion__estado=Organization.Estado.ACTIVA,
        )
        .first()
    )
    if not account:
        return {"ok": False, "error": "Cuenta de correo no encontrada, inactiva u organización suspendida."}
    with org_context(account.organizacion):
        return sync_email_account(account)


@app.periodic(cron="*/5 * * * *")
@app.task(name="channels.sincronizar_cuentas_correo", queue="canales")
def sincronizar_cuentas_correo_task(timestamp: int) -> dict:
    """Tarea periódica Procrastinate: sincroniza todas las cuentas de correo de orgs activas."""
    accounts = (
        EmailAccount.objects.unscoped()
        .select_related("canal", "organizacion")
        .filter(
            activo=True,
            canal__activo=True,
            organizacion__estado=Organization.Estado.ACTIVA,
        )
    )
    processed = 0
    for acc in accounts:
        with org_context(acc.organizacion):
            sync_email_account(acc)
        processed += 1
    return {"processed": processed}


def encolar_sincronizacion_correo(account_id: int):
    """Encola la sincronización en Procrastinate o la ejecuta en línea en desarrollo/tests."""
    if getattr(settings, "FLOWS_SYNC", False) or not getattr(settings, "DATABASE_URL", ""):
        return sincronizar_cuenta_correo_task(account_id)
    return sincronizar_cuenta_correo_task.defer(account_id=account_id)
