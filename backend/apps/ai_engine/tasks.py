from procrastinate.contrib.django import app

from . import reports


@app.periodic(cron="0 6 * * 1")  # lunes 06:00
@app.task(name="ia.reportes_semanales", queue="flujos")
def reportes_semanales_task(timestamp: int):
    return reports.generar_semanal()
