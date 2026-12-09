import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.campaigns.models import CsatResponse, CsatSettings, CsatSurvey
from apps.campaigns.services import reporte_csat
from apps.channels.meta import NormalizedInboundEvent
from apps.channels.models import Channel, OutboundCapture
from apps.core.models import Organization, Role, User
from apps.inbox.models import Conversation
from apps.inbox.services import ingest_inbound_message


@pytest.fixture
def env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    mk = lambda e, r: User.objects.create_user(  # noqa: E731
        email=e, password="Pass2026!!xx", nombre_completo=e, organizacion=org,
        rol=Role.objects.get(organizacion=org, nombre=r))
    admin, asesor = mk("a@csat.org", "Administrador"), mk("b@csat.org", "Asesor de Atención")
    canal = Channel.objects.create(organizacion=org, nombre="WA", tipo="whatsapp_cloud",
                                   external_id="9", waba_id="w")
    conv = Conversation.objects.create(organizacion=org, canal=canal, contacto_external_id="5037",
                                       contacto_nombre="Ana")
    return {"org": org, "admin": admin, "asesor": asesor, "canal": canal, "conv": conv}


def _evt(texto, i="m1"):
    return NormalizedInboundEvent(channel_tipo="whatsapp_cloud", channel_external_id="9",
                                  sender_external_id="5037", content=texto, external_message_id=i)


def _cerrar(conv):
    conv.estado = Conversation.Estado.RESUELTA
    conv.save(update_fields=["estado", "actualizado_en"])


def test_cierre_sin_activar_no_envia(env):
    _cerrar(env["conv"])
    assert not CsatSurvey.objects.exists()


def test_cierre_envia_una_vez_capturado_y_respuesta_alimenta_reporte(env):
    CsatSettings.objects.create(organizacion=env["org"], activa=True, texto="Califica 1-5")
    _cerrar(env["conv"])
    _cerrar(env["conv"])  # no duplica
    assert CsatSurvey.objects.count() == 1
    assert OutboundCapture.objects.count() == 1
    ingest_inbound_message(env["canal"], _evt("5 excelente"))
    assert Conversation.objects.count() == 1  # no abre conversación nueva
    r = CsatResponse.objects.get()
    assert (r.conversacion_id, r.puntaje, r.comentario) == (env["conv"].id, 5, "excelente")
    assert reporte_csat(env["org"])["promedio"] == 5
    ingest_inbound_message(env["canal"], _evt("hola", "m2"))  # ya respondida: flujo normal
    assert Conversation.objects.count() == 2


def test_respuesta_invalida_no_cuenta(env):
    CsatSettings.objects.create(organizacion=env["org"], activa=True)
    _cerrar(env["conv"])
    ingest_inbound_message(env["canal"], _evt("9"))
    assert not CsatResponse.objects.exists()


def test_config_api_y_rbac(env):
    c = APIClient()
    c.force_authenticate(env["admin"])
    assert c.get("/api/campanas/csat/configuracion/").json()["activa"] is False
    r = c.put("/api/campanas/csat/configuracion/", {"activa": True, "texto": "¿1-5?"}, format="json")
    assert r.status_code == 200 and r.json()["activa"] is True
    a = APIClient()
    a.force_authenticate(env["asesor"])
    assert a.put("/api/campanas/csat/configuracion/", {"activa": False}, format="json").status_code == 403


def test_nps_acepta_0_a_10_y_tendencia_por_asesor(env):
    from apps.campaigns.services import reporte_csat, tendencia_encuestas

    CsatSettings.objects.create(organizacion=env["org"], activa=True, tipo="nps")
    env["conv"].asignado_a = env["asesor"]
    env["conv"].save(update_fields=["asignado_a"])
    _cerrar(env["conv"])
    assert CsatSurvey.objects.get().tipo == "nps"
    ingest_inbound_message(env["canal"], _evt("10 genial"))
    r = CsatResponse.objects.get()
    assert (r.tipo, r.puntaje) == ("nps", 10)
    assert reporte_csat(env["org"])["respuestas"] == 0  # NPS no contamina el CSAT
    t = tendencia_encuestas(env["org"], "nps")
    assert t["general"] == {"respuestas": 1, "valor": 100.0}
    assert t["por_asesor"][0]["asesor"] == env["asesor"].nombre_completo
    assert len(t["por_periodo"]) == 1 and t["por_asesor"][0]["serie"][0]["valor"] == 100.0


def test_nps_fuera_de_rango_no_cuenta_y_csat_rechaza_6(env):
    CsatSettings.objects.create(organizacion=env["org"], activa=True, tipo="csat")
    _cerrar(env["conv"])
    ingest_inbound_message(env["canal"], _evt("6"))
    assert not CsatResponse.objects.exists()


def test_tendencia_api_valida_parametros_y_cambio_de_tipo_cambia_texto(env):
    c = APIClient()
    c.force_authenticate(env["admin"])
    assert c.get("/api/campanas/reportes/encuestas-tendencia/?tipo=xx").status_code == 400
    assert c.get("/api/campanas/reportes/encuestas-tendencia/?tipo=nps&agrupar=mes").status_code == 200
    assert "0" in c.put("/api/campanas/csat/configuracion/", {"tipo": "nps"}, format="json").json()["texto"]
    a = APIClient()
    a.force_authenticate(env["asesor"])
    assert a.get("/api/campanas/reportes/encuestas-tendencia/").status_code == 403
