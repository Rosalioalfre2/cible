from procrastinate.contrib.django import app

from apps.campaigns import services


@app.task(name="campanas.procesar_lote", queue="campanas")
def procesar_lote_task(campana_id: int):
    """Un lote por minuto: respeta el límite anti-ban y se re-agenda mientras queden pendientes."""
    if services.procesar_lote(campana_id):
        procesar_lote_task.configure(schedule_in={"seconds": 60}).defer(campana_id=campana_id)


@app.periodic(cron="* * * * *")
@app.task(name="campanas.procesar_secuencias", queue="campanas")
def procesar_secuencias_task(timestamp: int):
    services.lanzar_programadas()
    services.procesar_secuencias()
