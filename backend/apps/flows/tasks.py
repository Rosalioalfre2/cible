from django.conf import settings
from procrastinate.contrib.django import app

from apps.core.tenancy import org_context

from .models import FlowRun, FlowSettings


@app.task(name="flows.ejecutar_run", queue="flujos")
def ejecutar_run_task(run_id: int, entrada: str | None = None):
    from .engine import ejecutar_run

    run = (
        FlowRun.objects.unscoped()
        .select_related("flow", "flow__organizacion", "version")
        .filter(pk=run_id)
        .first()
    )
    if not run or run.estado in (
        FlowRun.Estado.COMPLETADO,
        FlowRun.Estado.DERIVADO,
        FlowRun.Estado.ERROR,
    ):
        return
    if not run.flow.organizacion.activo:
        return
    with org_context(run.flow.organizacion):
        ejecutar_run(run, entrada=entrada)
        if run.estado == FlowRun.Estado.ERROR:
            _reintento_automatico(run)
        if run.estado == FlowRun.Estado.ESPERANDO and run.esperando == "espera" and run.reanudar_en:
            encolar(
                run.id,
                delay=max(0, int((run.reanudar_en - run.actualizado_en).total_seconds())),
            )


def config_org(org) -> FlowSettings:
    return FlowSettings.objects.get_or_create(organizacion=org)[0]


def _reintento_automatico(run: FlowRun):
    """Reencola el run desde el nodo que falló, con backoff exponencial, hasta el límite de la BD."""
    cfg = config_org(run.flow.organizacion)
    if run.reintentos >= cfg.max_reintentos:
        return
    run.reintentos += 1
    run.estado = FlowRun.Estado.EN_CURSO
    run.save(update_fields=["estado", "reintentos", "actualizado_en"])
    encolar(run.id, delay=cfg.backoff_segundos * 2 ** (run.reintentos - 1))


def encolar(run_id: int, entrada: str | None = None, delay: int = 0):
    """Encola la ejecución en Procrastinate; con FLOWS_SYNC=True corre en línea (tests/dev)."""
    if getattr(settings, "FLOWS_SYNC", False):
        return ejecutar_run_task(run_id, entrada)
    job = ejecutar_run_task.configure(schedule_in={"seconds": delay}) if delay else ejecutar_run_task
    job.defer(run_id=run_id, entrada=entrada)
