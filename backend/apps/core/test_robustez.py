# ruff: noqa: F811
"""Robustez sin infraestructura nueva: idempotencia de webhooks, /health y exportación por organización."""

import csv
import io
import json
import zipfile
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.ai_engine.models import AIProviderConfig
from apps.channels.meta import NormalizedInboundEvent
from apps.channels.models import Channel
from apps.contacts.models import Contact
from apps.core import health
from apps.core.models import SecurityAuditLog
from apps.core.test_multiorg_isolation import two_orgs  # noqa: F401  (fixture)
from apps.inbox import services as inbox_services
from apps.inbox.models import Conversation, Message


def _canal(org, nombre="WA", ext="phone_1"):
    return Channel.objects.create(
        organizacion=org, nombre=nombre, tipo=Channel.TipoCanal.WHATSAPP_CLOUD, external_id=ext
    )


def _evento(ext_msg="wamid.1", texto="Hola"):
    return NormalizedInboundEvent(
        channel_tipo="whatsapp_cloud",
        channel_external_id="phone_1",
        sender_external_id="50370000001",
        sender_name="Ana",
        content=texto,
        external_message_id=ext_msg,
    )


# ---------------------------------------------------------------------------
# Idempotencia
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_ingesta_duplicada_no_crea_segundo_mensaje(two_orgs):
    canal = _canal(two_orgs["org_a"])
    m1 = inbox_services.ingest_inbound_message(canal, _evento())
    m2 = inbox_services.ingest_inbound_message(canal, _evento())
    assert m1.id == m2.id
    assert Message.objects.unscoped().filter(external_message_id="wamid.1").count() == 1
    assert m1.canal_id == canal.id


@pytest.mark.django_db
def test_restriccion_unica_solo_aplica_a_entrantes_del_mismo_canal(two_orgs):
    org = two_orgs["org_a"]
    c1, c2 = _canal(org, "WA1", "p1"), _canal(org, "WA2", "p2")
    conv1 = Conversation.objects.create(organizacion=org, canal=c1, contacto_external_id="x")
    conv2 = Conversation.objects.create(organizacion=org, canal=c2, contacto_external_id="x")

    def crear(conv, direccion="entrante"):
        return Message.objects.create(
            organizacion=org, conversacion=conv, direccion=direccion, external_message_id="dup"
        )

    crear(conv1)
    crear(conv2)  # otro canal: permitido
    crear(conv1, "saliente")  # saliente: permitido
    with pytest.raises(IntegrityError), transaction.atomic():
        crear(conv1)


@pytest.mark.django_db
def test_carrera_de_reintentos_devuelve_el_mensaje_ganador(two_orgs, monkeypatch):
    """Si el INSERT pierde la carrera (IntegrityError), se devuelve el mensaje existente."""
    org = two_orgs["org_a"]
    canal = _canal(org)
    conv = Conversation.objects.create(organizacion=org, canal=canal, contacto_external_id="x")
    ganador = Message.objects.create(
        organizacion=org, conversacion=conv, direccion="entrante", external_message_id="wamid.1"
    )

    def perdedor(*a, **k):
        raise IntegrityError("uniq_msg_entrante_canal_extid")

    monkeypatch.setattr(inbox_services, "_ingest_inbound_message", perdedor)
    assert inbox_services.ingest_inbound_message(canal, _evento()).id == ganador.id


@pytest.mark.django_db
def test_webhook_telegram_reintentado_no_duplica(two_orgs):
    ch = Channel(organizacion=two_orgs["org_a"], nombre="TG", tipo=Channel.TipoCanal.TELEGRAM)
    ch.access_token = "7000111222:AAH-token"
    ch.app_secret = "tg-secret"
    ch.save()
    update = {
        "update_id": 1,
        "message": {
            "message_id": 42,
            "from": {"id": 5551234, "is_bot": False, "first_name": "Lucía"},
            "chat": {"id": 5551234, "type": "private"},
            "date": 1765000000,
            "text": "Hola",
        },
    }
    for _ in range(2):
        r = APIClient().post(
            f"/api/channels/webhooks/telegram/{ch.webhook_public_token}/",
            data=json.dumps(update),
            content_type="application/json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="tg-secret",
        )
        assert r.status_code == 200, r.content
    assert Message.objects.unscoped().filter(canal=ch, external_message_id="tg_5551234_42").count() == 1


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------


def test_clasificar_worker():
    ahora = timezone.now()
    assert health.clasificar_worker(ahora - timedelta(seconds=10), 3, ahora) == "ok"
    assert health.clasificar_worker(ahora - timedelta(minutes=10), 2, ahora) == "error"
    assert health.clasificar_worker(None, 0, ahora) == "inactivo"


@pytest.mark.django_db
def test_health_expone_worker_e_ia_sin_secretos(two_orgs):
    org = two_orgs["org_a"]
    AIProviderConfig.objects.create(organizacion=org, nombre="Sin clave", tipo="openai")
    r = APIClient().get("/api/core/health/")
    assert r.status_code == 200
    assert r.data["database"] == "ok"
    assert r.data["worker"]["estado"] == "no_disponible"  # SQLite local: sin tablas de procrastinate
    assert r.data["ia"] == {"estado": "mock", "activos": 1, "modo_mock": 1}
    assert "Sin clave" not in json.dumps(r.data)


# ---------------------------------------------------------------------------
# Exportación
# ---------------------------------------------------------------------------


def _zip_de(respuesta) -> dict[str, list[dict]]:
    zf = zipfile.ZipFile(io.BytesIO(b"".join(respuesta.streaming_content)))
    return {
        n: list(csv.DictReader(io.StringIO(zf.read(n).decode("utf-8-sig")))) for n in zf.namelist()
    }


@pytest.mark.django_db
def test_exportar_organizacion_solo_admin_y_solo_su_org(two_orgs):
    a, b = two_orgs["org_a"], two_orgs["org_b"]
    Contact.objects.create(organizacion=a, nombre="=cmd()", correo="a@x.org")
    Contact.objects.create(organizacion=b, nombre="Secreto B")
    canal = _canal(a)
    inbox_services.ingest_inbound_message(canal, _evento())

    r = two_orgs["ca"].get("/api/core/organizacion/exportar/")
    assert r.status_code == 200
    assert r["Content-Type"] == "application/zip"
    datos = _zip_de(r)
    assert set(datos) == {"contactos.csv", "conversaciones.csv", "mensajes.csv"}
    nombres = [c["nombre"] for c in datos["contactos.csv"]]
    assert "'=cmd()" in nombres and "Secreto B" not in nombres
    assert datos["mensajes.csv"][0]["contenido"] == "Hola"
    assert datos["mensajes.csv"][0]["creado_en"][2] == "/"  # dd/mm/yyyy HH:mm
    assert SecurityAuditLog.objects.filter(evento="ORG_EXPORT", organizacion=a).exists()

    # Sin el permiso -> 403
    sin_permiso = two_orgs["admin_a"]
    sin_permiso.rol.permisos.remove(
        *sin_permiso.rol.permisos.filter(codigo="core:organizacion:exportar")
    )
    assert two_orgs["ca"].get("/api/core/organizacion/exportar/").status_code == 403
    assert APIClient().get("/api/core/organizacion/exportar/").status_code in (401, 403)


@pytest.mark.django_db
def test_comando_exportar_organizacion(two_orgs, tmp_path):
    Contact.objects.create(organizacion=two_orgs["org_b"], nombre="Solo B")
    destino = tmp_path / "b.zip"
    call_command("exportar_organizacion", slug="org-b", salida=str(destino))
    with zipfile.ZipFile(destino) as zf:
        assert "Solo B" in zf.read("contactos.csv").decode("utf-8-sig")


# ---------------------------------------------------------------------------
# Aislamiento: endpoints de solo lectura/agregados sin detalle por pk (complementa OBJETIVOS)
# ---------------------------------------------------------------------------

LECTURAS_AGREGADAS = [
    "/api/campanas/csat/",
    "/api/campanas/configuracion/",
    "/api/campanas/reportes/csat/",
    "/api/campanas/reportes/sla/",
    "/api/campanas/reportes/tiempos-respuesta/",
    "/api/contacts/contactos/exportar/",
    "/api/contacts/solicitudes-habeas-data/resumen/",
    "/api/crm/casos/calendario/",
    "/api/crm/actividades/resumen-semaforo/",
    "/api/ia/uso/",
    "/api/ia/consumo/",
    "/api/inbox/conversaciones/resumen/",
]


@pytest.mark.django_db
@pytest.mark.parametrize("url", LECTURAS_AGREGADAS)
def test_lecturas_agregadas_de_org_b_no_filtran_datos_de_a(two_orgs, url):
    from apps.core.test_multiorg_isolation import _crear_objetos_org_a

    _crear_objetos_org_a(two_orgs)
    r = two_orgs["cb"].get(url)
    assert r.status_code == 200, f"{url} -> {r.status_code}"
    if hasattr(r, "data"):
        cuerpo = json.dumps(r.data, default=str)
    else:  # descarga xlsx (ZIP): se concatena su contenido descomprimido
        with zipfile.ZipFile(io.BytesIO(r.getvalue())) as zf:
            cuerpo = "".join(zf.read(n).decode("utf-8", "ignore") for n in zf.namelist())
    for marca in ("Org A", "Caso A", "Hola A", "SLA A", "Doc Secreto A", "VIP A", "WA Org A"):
        assert marca not in cuerpo, f"{url} filtró '{marca}' a Org B"
