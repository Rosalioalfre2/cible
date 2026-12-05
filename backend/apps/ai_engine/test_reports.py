from datetime import date, timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.channels.models import Channel
from apps.core.models import Organization, Role, User
from apps.inbox.models import Conversation, Message

from . import reports
from .models import AIProviderConfig, AIReport, AITaskRoute, AIUsageLog


@pytest.fixture
def env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    mk = lambda e, r: User.objects.create_user(  # noqa: E731
        email=e, password="Pass2026!!xx", nombre_completo=e, organizacion=org,
        rol=Role.objects.get(organizacion=org, nombre=r))
    canal = Channel.objects.create(organizacion=org, nombre="WA", tipo="whatsapp_cloud",
                                   external_id="9", waba_id="w")
    conv = Conversation.objects.create(organizacion=org, canal=canal, contacto_external_id="1")
    desde, hasta = reports.semana_anterior()
    for t in ["quiero informacion de becas", "informacion sobre becas por favor",
              "servicio malo y muy lento", "pesimo, quiero reclamar", "nunca responden, molesto"]:
        m = Message.objects.create(organizacion=org, conversacion=conv, direccion="entrante",
                                   contenido=t)
        Message.objects.filter(pk=m.pk).update(creado_en=timezone.now() - timedelta(days=7))
    return {"org": org, "canal": canal, "admin": mk("a@r.org", "Administrador"),
            "asesor": mk("b@r.org", "Asesor de Atención"), "rango": (desde, hasta)}


def test_semana_anterior_es_lunes_a_domingo():
    d, h = reports.semana_anterior(date(2026, 12, 4))
    assert (d.weekday(), h.weekday(), (h - d).days) == (0, 6, 6)


def test_reporte_sin_ruta_calcula_temas_y_alerta(env, settings):
    settings.AI_REPORT_TOPIC_SIMILARITY = 0.3  # el mock es bolsa de palabras: similitud baja
    d, h = env["rango"]
    # Mensajes con 7 días de antigüedad caen en la semana previa solo si coincide el rango.
    r = reports.generar_reporte(env["canal"], d - timedelta(days=30), h + timedelta(days=30))
    assert r.estado == AIReport.Estado.PARCIAL and r.total_mensajes == 5
    assert r.mensajes_negativos == 3 and r.alerta_sentimiento is True
    assert r.temas[0]["mensajes"] >= 2
    assert reports.generar_reporte(env["canal"], d - timedelta(days=30),
                                   h + timedelta(days=30)).id == r.id  # idempotente


def test_reporte_con_proveedor_mock_registra_uso(env):
    prov = AIProviderConfig.objects.create(organizacion=env["org"], nombre="P", tipo="openai",
                                           modelos=["m"])
    AITaskRoute.objects.create(organizacion=env["org"], funcion="resumen", proveedor=prov, modelo="m")
    r = reports.generar_reporte(env["canal"], date.today() - timedelta(days=30), date.today())
    assert r.estado == AIReport.Estado.OK and r.es_mock and r.resumen.startswith("[MOCK")
    assert AIUsageLog.objects.filter(funcion="resumen", es_mock=True).exists()


def test_tope_de_gasto_degrada_a_parcial(env):
    from decimal import Decimal
    prov = AIProviderConfig.objects.create(organizacion=env["org"], nombre="P", tipo="openai",
                                           modelos=["m"], tope_diario_usd=Decimal("0.01"))
    AITaskRoute.objects.create(organizacion=env["org"], funcion="resumen", proveedor=prov, modelo="m")
    AIUsageLog.objects.create(organizacion=env["org"], funcion="x", proveedor=prov,
                              costo_usd=Decimal("0.5"))
    r = reports.generar_reporte(env["canal"], date.today() - timedelta(days=30), date.today())
    assert r.estado == AIReport.Estado.PARCIAL and "tope" in r.error


def test_api_listar_generar_y_rbac(env):
    c = APIClient()
    c.force_authenticate(env["admin"])
    r = c.post("/api/ia/reportes/generar/", {"canal": env["canal"].id}, format="json")
    assert r.status_code == 200
    assert c.get("/api/ia/reportes/?alerta=true").json()["count"] in (0, 1)
    a = APIClient()
    a.force_authenticate(env["asesor"])
    assert a.get("/api/ia/reportes/").status_code == 403
    assert a.post("/api/ia/reportes/generar/", {"canal": env["canal"].id}, format="json").status_code == 403
