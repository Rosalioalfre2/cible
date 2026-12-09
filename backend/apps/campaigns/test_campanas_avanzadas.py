# ruff: noqa: F811 - la fixture `env` se reutiliza de tests.py
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from apps.campaigns import services
from apps.campaigns.models import Campaign, Template, ZonaHorariaRegla
from apps.campaigns.tests import _api, env  # noqa: F401 - fixture compartido
from apps.contacts.models import Contact, ContactTag
from apps.inbox.models import Conversation, Message


def _campana(env, **kw):
    return Campaign.objects.create(
        organizacion=env["org"], nombre="C", canal=env["canal"], mensaje="Hola", **kw
    )


def test_audiencia_incluye_excluye_y_conteo_previo(env):
    org, vip = env["org"], env["tag"]
    otra = ContactTag.objects.create(organizacion=org, nombre="moroso")
    env["contactos"][0].etiquetas.add(otra)
    assert services.conteo_audiencia(org, [vip.id]) == {"total": 3, "enviables": 2, "omitidos": 1}
    assert services.conteo_audiencia(org, [vip.id], [otra.id])["total"] == 2
    r = _api(env["admin"]).post(
        "/api/campanas/campanas/audiencia/",
        {"etiquetas": [vip.id], "etiquetas_excluir": [otra.id]}, format="json",
    )
    assert r.status_code == 200 and r.json()["total"] == 2
    c = _campana(env)
    c.etiquetas.add(vip)
    c.etiquetas_excluir.add(otra)
    assert services.preparar_campana(c) == 2


def test_api_rechaza_etiqueta_incluida_y_excluida(env):
    r = _api(env["admin"]).post(
        "/api/campanas/campanas/",
        {"nombre": "X", "canal": env["canal"].id, "mensaje": "m",
         "etiquetas": [env["tag"].id], "etiquetas_excluir": [env["tag"].id]}, format="json",
    )
    assert r.status_code == 400 and "etiquetas_excluir" in r.json()["errors"]


def test_hora_local_por_zona_con_regla_en_bd(env):
    org = env["org"]  # zona de la organización: America/El_Salvador (UTC-6)
    ZonaHorariaRegla.objects.create(organizacion=org, pais="México", zona_horaria="America/Mexico_City")
    sv, mx = env["contactos"][0], env["contactos"][1]
    mx.pais = "méxico"
    mx.save()
    sv.pais = "Atlantida"  # sin regla → zona de la organización
    sv.save()
    c = _campana(env, hora_envio_local=time(9, 0), programada_en=datetime(2030, 1, 10, 12, 0, tzinfo=UTC))
    c.etiquetas.add(env["tag"])
    services.preparar_campana(c)
    p = {d.contacto_id: d.proximo_intento_en for d in c.destinatarios.all()}
    # 12:00 UTC = 06:00 SV → 09:00 SV (15:00 UTC) mismo día; en México (UTC-6 en enero) igual
    assert p[sv.id] == datetime(2030, 1, 10, 15, 0, tzinfo=UTC)
    # si la hora local ya pasó, pasa al día siguiente
    base = datetime(2030, 1, 10, 20, 0, tzinfo=UTC)
    assert services.proximo_envio_local(base, time(9, 0), ZoneInfo("America/El_Salvador")) == datetime(
        2030, 1, 11, 15, 0, tzinfo=UTC
    )
    assert services.zona_de(mx, {"méxico": "America/Mexico_City"}, "America/El_Salvador").key == "America/Mexico_City"
    assert services.zona_de(sv, {}, "Zona/Mala").key == "UTC"


def test_zona_api_valida_zona_y_duplicado(env):
    a = _api(env["admin"])
    ok = a.post("/api/campanas/zonas-horarias/", {"pais": "Perú", "zona_horaria": "America/Lima"}, format="json")
    assert ok.status_code == 201
    assert a.post("/api/campanas/zonas-horarias/", {"pais": "perú", "zona_horaria": "America/Lima"}, format="json").status_code == 400
    assert a.post("/api/campanas/zonas-horarias/", {"pais": "X", "zona_horaria": "No/Existe"}, format="json").status_code == 400
    assert _api(env["asesor"]).post("/api/campanas/zonas-horarias/", {"pais": "Y", "zona_horaria": "UTC"}, format="json").status_code == 403


def test_ab_determinista_con_reparto_y_envia_plantilla_por_variante(env):
    org, canal = env["org"], env["canal"]
    for i in range(40):
        Contact.objects.create(organizacion=org, nombre=f"B{i}", telefono=f"+5038100{i:04d}").etiquetas.add(env["tag"])
    ta = Template.objects.create(organizacion=org, canal=canal, nombre="a", estado="APPROVED")
    tb = Template.objects.create(organizacion=org, canal=canal, nombre="b", estado="APPROVED")
    c = _campana(env, plantilla=ta, plantilla_b=tb, porcentaje_b=30)
    c.etiquetas.add(env["tag"])
    services.preparar_campana(c)
    v1 = {d.contacto_id: d.variante for d in c.destinatarios.all()}
    assert 0 < list(v1.values()).count("B") < len(v1) * 0.6
    assert services.variante_de(c.id, 7, 30) == services.variante_de(c.id, 7, 30)
    assert services.variante_de(c.id, 7, 0) == "A" and services.variante_de(c.id, 7, 100) == "B"
    services.iniciar_campana(c)
    services.procesar_lote(c.id)
    from apps.channels.models import OutboundCapture

    usados = set(OutboundCapture.objects.values_list("payload__template__name", flat=True))
    assert usados <= {"a", "b"}


def test_metricas_entrega_respuesta_y_por_variante(env):
    org, canal = env["org"], env["canal"]
    c = _campana(env)
    c.etiquetas.add(env["tag"])
    services.iniciar_campana(c)
    services.procesar_lote(c.id)
    envs = list(c.destinatarios.filter(estado="enviado"))
    assert len(envs) == 2 and all(d.external_message_id for d in envs)
    d1, d2 = envs
    d2.variante = "B"
    d2.save()
    assert services.registrar_estado_entrega(org, d1.external_message_id, "leido")
    services.registrar_estado_entrega(org, d1.external_message_id, "entregado")  # no retrocede
    services.registrar_estado_entrega(org, d2.external_message_id, "fallido")
    assert not services.registrar_estado_entrega(org, "desconocido", "leido")
    conv = Conversation.objects.create(
        organizacion=org, canal=canal, contacto_external_id="".join(ch for ch in d1.contacto.telefono if ch.isdigit())
    )
    Message.objects.create(organizacion=org, conversacion=conv, direccion="entrante", contenido="gracias")
    m = services.metricas_campana(c)
    assert m["total"] == {"enviados": 1, "entregados": 1, "leidos": 1, "fallidos": 1, "respondidos": 1}
    assert m["por_variante"]["B"]["fallidos"] == 1 and m["por_variante"]["A"]["respondidos"] == 1
    r = _api(env["admin"]).get(f"/api/campanas/campanas/{c.id}/metricas/")
    assert r.status_code == 200 and r.json()["total"]["leidos"] == 1
    assert _api(env["asesor"]).get(f"/api/campanas/campanas/{c.id}/metricas/").status_code == 403
