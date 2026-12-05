from procrastinate.contrib.django import app

from apps.social import services


@app.task(name="social.aplicar_reglas", queue="social")
def aplicar_reglas_task(comentario_id: int):
    services.aplicar_reglas(comentario_id)


@app.periodic(cron="* * * * *")
@app.task(name="social.publicar_vencidas", queue="social")
def publicar_vencidas_task(timestamp: int):
    services.publicar_vencidas()
