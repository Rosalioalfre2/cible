from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.campaigns import services
from apps.campaigns.models import (
    Campaign,
    CampaignRecipient,
    CampaignSettings,
    Sequence,
    SequenceStep,
)
from apps.channels.models import Channel, OutboundCapture
from apps.contacts.models import Contact, ContactTag
from apps.core.models import Organization, Role, User
from apps.inbox.models import Conversation


@pytest.fixture
def env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    admin = User.objects.create_user(
        email="admin.camp@ong.org", password="SuperPassword2026!", nombre_completo="Admin",
        organizacion=org, rol=Role.objects.get(organizacion=org, nombre="Administrador"),
    )
    asesor = User.objects.create_user(
        email="asesor.camp@ong.org", password="AsesorPassword2026!", nombre_completo="Asesor",
        organizacion=org, rol=Role.objects.get(organizacion=org, nombre="Asesor de Atención"),
    )
    canal = Channel.objects.create(
        organizacion=org, nombre="WA", tipo="whatsapp_cloud", external_id="123", waba_id="w1",
        configuracion={"plantillas_simuladas": [
            {"id": "1", "name": "bienvenida", "language": "es", "category": "UTILITY",
             "status": "APPROVED", "components": [{"type": "BODY", "text": "Hola {{1}}"}]}
        ]},
    )
    tag = ContactTag.objects.create(organizacion=org, nombre="vip")
    contactos = []
    for i, hd in enumerate(["opt_in", "pendiente", "opt_out"]):
        c = Contact.objects.create(
            organizacion=org, nombre=f"C{i}", telefono=f"+5037000000{i}", habeas_data_estado=hd
        )
        c.etiquetas.add(tag)
        contactos.append(c)
    Contact.objects.create(organizacion=org, nombre="SinTag", telefono="+50370000099")
    return {"org": org, "admin": admin, "asesor": asesor, "canal": canal, "tag": tag, "contactos": contactos}


def _api(u):
    c = APIClient()
    c.force_authenticate(user=u)
    return c


def test_sincronizar_plantillas_idempotente_en_captura(env):
    api = _api(env["admin"])
    for _ in range(2):
        r = api.post("/api/campanas/plantillas/sincronizar/", {"canal": env["canal"].id}, format="json")
        assert r.status_code == 200
    assert r.data == {"creadas": 0, "actualizadas": 1}
    assert api.get("/api/campanas/plantillas/").data["results"][0]["cuerpo"] == "Hola {{1}}"


def test_campana_segmenta_respeta_optout_y_limite_por_minuto(env):
    CampaignSettings.objects.create(organizacion=env["org"], mensajes_por_minuto=1)
    api = _api(env["admin"])
    r = api.post("/api/campanas/campanas/", {
        "nombre": "Aviso", "canal": env["canal"].id, "mensaje": "Hola", "etiquetas": [env["tag"].id],
    }, format="json")
    assert r.status_code == 201, r.data
    cid = r.data["id"]
    r = api.post(f"/api/campanas/campanas/{cid}/lanzar/")
    assert r.status_code == 200
    # Segmento = 3 con etiqueta; opt_out omitido; límite 1/min => 1 enviado, 1 pendiente
    assert r.data["resumen"] == {"total": 3, "pendientes": 1, "enviados": 1, "fallidos": 0, "omitidos": 1}
    assert r.data["estado"] == "en_curso"
    assert not OutboundCapture.objects.filter(destinatario="50370000002").exists()
    assert services.procesar_lote(cid) is False
    assert Campaign.objects.get(pk=cid).estado == "completada"
    assert OutboundCapture.objects.count() == 2


def test_optout_posterior_a_preparar_se_omite(env):
    c = Campaign.objects.create(organizacion=env["org"], nombre="x", canal=env["canal"], mensaje="Hola")
    services.iniciar_campana(c)
    Contact.objects.filter(pk=env["contactos"][0].pk).update(habeas_data_estado="opt_out")
    services.procesar_lote(c.id)
    d = CampaignRecipient.objects.get(campana=c, contacto=env["contactos"][0])
    assert d.estado == "omitido" and d.error == "opt_out"


def test_reintentos_y_fallo_definitivo(env, monkeypatch):
    monkeypatch.setattr(services, "_enviar", lambda *a: (False, "boom", ""))
    CampaignSettings.objects.create(organizacion=env["org"], max_reintentos=2, reintento_minutos=0)
    c = Campaign.objects.create(organizacion=env["org"], nombre="x", canal=env["canal"], mensaje="Hola")
    c.etiquetas.add(env["tag"])
    services.iniciar_campana(c)
    assert services.procesar_lote(c.id) is True   # intento 1: queda pendiente con reintento
    assert services.procesar_lote(c.id) is False  # intento 2: fallido definitivo
    assert c.destinatarios.filter(estado="fallido", intentos=2, error="boom").count() == 2
    assert Campaign.objects.get(pk=c.id).estado == "completada"


def test_secuencia_drip_avanza_y_se_detiene_con_optout(env):
    seq = Sequence.objects.create(organizacion=env["org"], nombre="S", canal=env["canal"])
    SequenceStep.objects.create(secuencia=seq, orden=1, espera_horas=0, mensaje="uno")
    SequenceStep.objects.create(secuencia=seq, orden=2, espera_horas=24, mensaje="dos")
    ok, out = env["contactos"][0], env["contactos"][2]
    services.inscribir(seq, ok)
    services.inscribir(seq, out)
    assert services.procesar_secuencias() == 1
    ins = seq.inscripciones.get(contacto=ok)
    assert ins.paso_actual == 1 and ins.proximo_envio_en > timezone.now() + timedelta(hours=23)
    assert seq.inscripciones.get(contacto=out).estado == "detenida"
    assert services.procesar_secuencias() == 0  # aún no vence el paso 2


def test_reportes_sla_tiempos_y_csat(env):
    org, canal, ahora = env["org"], env["canal"], timezone.now()
    c1 = Conversation.objects.create(
        organizacion=org, canal=canal, contacto_external_id="a", asignado_a=env["asesor"],
        sla_incumplido=True, primera_respuesta_en=ahora + timedelta(seconds=60),
    )
    Conversation.objects.create(organizacion=org, canal=canal, contacto_external_id="b")
    api = _api(env["admin"])
    sla = api.get("/api/campanas/reportes/sla/").data
    assert (sla["total"], sla["incumplidas"], sla["cumplimiento_pct"]) == (2, 1, 50.0)
    t = api.get("/api/campanas/reportes/tiempos-respuesta/").data
    assert t["respondidas"] == 1 and 59 <= t["primera_respuesta_promedio_seg"] <= 62
    assert t["por_asesor"][0]["asesor"] == "Asesor"
    assert api.post("/api/campanas/csat/", {"conversacion": c1.id, "puntaje": 6}, format="json").status_code == 400
    assert api.post("/api/campanas/csat/", {"conversacion": c1.id, "puntaje": 4}, format="json").status_code == 201
    csat = api.get("/api/campanas/reportes/csat/").data
    assert csat["promedio"] == 4.0 and csat["distribucion"]["4"] == 1
    assert api.get("/api/campanas/reportes/sla/?desde=mal").status_code == 400


def test_rbac_asesor_no_gestiona_ni_ve_reportes(env):
    api = _api(env["asesor"])
    assert api.post("/api/campanas/campanas/", {}, format="json").status_code == 403
    assert api.get("/api/campanas/reportes/sla/").status_code == 403
