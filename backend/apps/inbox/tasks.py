from procrastinate.contrib.django import app

from apps.inbox import services


# Cola "canales": ya la atiende el worker, evita añadir una cola nueva.
@app.periodic(cron="* * * * *")
@app.task(name="inbox.vigilar_sla", queue="canales")
def vigilar_sla_task(timestamp: int) -> int:
    return services.marcar_sla_vencidos()
