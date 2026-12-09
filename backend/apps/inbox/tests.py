import asyncio
import json
import logging
from datetime import timedelta
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.channels.meta import compute_meta_hmac_signature
from apps.channels.models import Channel, OutboundCapture
from apps.core.authentication import emitir_refresh_token
from apps.core.models import Department, Organization, Role, User
from apps.inbox.models import ACDRule, Conversation, InternalNote, Message, QuickReply, SLAPolicy
from apps.inbox.realtime import publish_inbox_event, subscribe_local
from apps.inbox.sse import inbox_sse_stream_view


def _make_png(name: str = "foto.png") -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", (32, 32), color=(13, 148, 136)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@pytest.fixture
def inbox_env(db):
    cache.clear()
    call_command("seed_permisos")
    org = Organization.objects.first()
    admin_role = Role.objects.get(organizacion=org, nombre="Administrador")
    asesor_role = Role.objects.get(organizacion=org, nombre="Asesor de Atención")
    dep = Department.objects.create(organizacion=org, nombre="Atención Social")

    admin = User.objects.create_user(
        email="admin.inbox@ong.org",
        password="AdminPassword2026!",
        nombre_completo="Admin Inbox",
        organizacion=org,
        rol=admin_role,
        en_servicio=True,
    )
    asesor1 = User.objects.create_user(
        email="ana@ong.org",
        password="AsesorPassword2026!",
        nombre_completo="Ana Asesora",
        organizacion=org,
        rol=asesor_role,
        en_servicio=True,
    )
    asesor1.departamentos.add(dep)

    asesor2 = User.objects.create_user(
        email="luis@ong.org",
        password="AsesorPassword2026!",
        nombre_completo="Luis Asesor",
        organizacion=org,
        rol=asesor_role,
        en_servicio=True,
    )
    asesor2.departamentos.add(dep)

    wa_channel = Channel(
        organizacion=org,
        nombre="WhatsApp ONG",
        tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
        external_id="wa_phone_001",
        departamento_default=dep,
    )
    wa_channel.access_token = "EAAG-test-token-123"
    wa_channel.app_secret = "wa-hmac-secret-2026"
    wa_channel.verify_token = "wa-verify-2026"
    wa_channel.save()

    return {
        "org": org,
        "dep": dep,
        "admin": admin,
        "asesor1": asesor1,
        "asesor2": asesor2,
        "channel": wa_channel,
    }


def _client(user: User | None = None) -> APIClient:
    c = APIClient()
    if user is not None:
        c.force_authenticate(user=user)
    return c


@pytest.mark.django_db(transaction=True)
def test_e2e_captura_signed_webhook_to_message_notify_sse_and_captured_reply(inbox_env, caplog):
    """Test E2E obligatorio en modo captura:
    webhook firmado (HMAC) -> Message -> evento NOTIFY/SSE -> respuesta saliente capturada en tabla.
    """
    org = inbox_env["org"]
    ch = inbox_env["channel"]
    admin = inbox_env["admin"]

    SLAPolicy.objects.create(
        organizacion=org,
        nombre="SLA General",
        primera_respuesta_minutos=15,
        resolucion_minutos=120,
        es_default=True,
    )

    # 1. Suscribir consumidor SSE/NOTIFY antes del webhook
    queue, unsubscribe = subscribe_local(org.id)
    try:
        with override_settings(OUTBOUND_MODE="captura"), caplog.at_level(
            logging.INFO, logger="apps.inbox.pipeline"
        ):
            # 2. Webhook firmado con HMAC-SHA256
            payload = {
                "object": "whatsapp_business_account",
                "entry": [
                    {
                        "id": "waba_e2e",
                        "changes": [
                            {
                                "field": "messages",
                                "value": {
                                    "metadata": {"phone_number_id": ch.external_id},
                                    "contacts": [
                                        {"wa_id": "50375550001", "profile": {"name": "Lucía E2E"}}
                                    ],
                                    "messages": [
                                        {
                                            "id": "wamid.E2E.001",
                                            "from": "50375550001",
                                            "timestamp": str(int(timezone.now().timestamp())),
                                            "type": "text",
                                            "text": {"body": "Buenas tardes, quiero apoyar a la ONG"},
                                        }
                                    ],
                                },
                            }
                        ],
                    }
                ],
            }
            raw = json.dumps(payload).encode("utf-8")
            sig = compute_meta_hmac_signature(raw, "wa-hmac-secret-2026")

            r_wh = _client().post(
                f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
                data=raw,
                content_type="application/json",
                HTTP_X_HUB_SIGNATURE_256=sig,
            )
            assert r_wh.status_code == 200
            assert r_wh.data["ingested"] == 1

            # 3. Verificar Message y Conversation en BD
            conv = Conversation.objects.get(canal=ch, contacto_external_id="50375550001")
            inbound_msg = Message.objects.get(conversacion=conv, external_message_id="wamid.E2E.001")
            assert inbound_msg.direccion == Message.Direccion.ENTRANTE
            assert conv.no_leidos == 1
            assert conv.sla_primera_respuesta_vence_en is not None

            # 4. Verificar evento NOTIFY recibido en el bus SSE
            inbound_event = queue.get_nowait()
            assert inbound_event["event"] == "message.created"
            assert inbound_event["data"]["conversacion_id"] == conv.id
            assert inbound_event["data"]["mensaje_id"] == inbound_msg.id
            assert inbound_event["data"]["direccion"] == "entrante"

            # 5. Verificar logging estructurado JSON del pipeline de ingesta
            structured_events = [json.loads(rec.message)["event"] for rec in caplog.records]
            assert "ingest.message_created" in structured_events
            assert "ingest.sla_applied" in structured_events

            # 6. Asesor/Admin responde en la conversación -> respuesta saliente capturada en tabla
            r_reply = _client(admin).post(
                f"/api/inbox/conversaciones/{conv.id}/mensajes/",
                {"tipo": "text", "contenido": "¡Gracias Lucía! Te comparto los pasos."},
                format="json",
            )
            assert r_reply.status_code == 201
            assert r_reply.data["estado_entrega"] == Message.EstadoEntrega.CAPTURADO

            # Verificar fila en tabla OutboundCapture
            capture = OutboundCapture.objects.get(mensaje_id_ref=r_reply.data["id"])
            assert capture.modo == OutboundCapture.Modo.CAPTURA
            assert capture.estado == OutboundCapture.Estado.CAPTURADO
            assert capture.destinatario == "50375550001"
            assert capture.payload["text"]["body"] == "¡Gracias Lucía! Te comparto los pasos."

            # Verificar evento SSE del mensaje saliente y SLA primera respuesta registrada
            outbound_event = queue.get_nowait()
            assert outbound_event["event"] == "message.created"
            assert outbound_event["data"]["direccion"] == "saliente"
            conv.refresh_from_db()
            assert conv.primera_respuesta_en is not None
            assert conv.no_leidos == 0
    finally:
        unsubscribe()


@pytest.mark.django_db
def test_pg_notify_called_when_postgresql_vendor(inbox_env):
    org = inbox_env["org"]
    mock_cursor = MagicMock()
    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_cursor

    with (
        patch.object(connection, "vendor", "postgresql"),
        patch.object(connection, "cursor", return_value=mock_cm),
        patch.object(connection, "in_atomic_block", False),
    ):
        publish_inbox_event(org.id, "message.created", {"conversacion_id": 42, "mensaje_id": 99})

    mock_cursor.execute.assert_called_once()
    sql, params = mock_cursor.execute.call_args[0]
    assert "pg_notify" in sql
    assert params[0] == f"inbox_org_{org.id}"
    payload = json.loads(params[1])
    assert payload["event"] == "message.created"
    assert payload["data"]["conversacion_id"] == 42


@pytest.mark.django_db(transaction=True)
def test_sse_asgi_endpoint_auth_and_live_streaming(inbox_env):
    rf = RequestFactory()
    admin = inbox_env["admin"]
    asesor1 = inbox_env["asesor1"]
    asesor2 = inbox_env["asesor2"]
    org = inbox_env["org"]
    access_admin = str(emitir_refresh_token(admin).access_token)
    access_asesor2 = str(emitir_refresh_token(asesor2).access_token)

    async def _run():
        # Sin token -> 401
        req_unauth = rf.get("/api/inbox/stream/")
        resp_unauth = await inbox_sse_stream_view(req_unauth)
        assert resp_unauth.status_code == 401

        # Token válido -> 200 text/event-stream, recibe connected + evento publicado
        req_ok = rf.get(f"/api/inbox/stream/?token={access_admin}&max_events=1&heartbeat=5")
        resp_ok = await inbox_sse_stream_view(req_ok)
        assert resp_ok.status_code == 200
        assert resp_ok["Content-Type"] == "text/event-stream"

        stream = resp_ok.streaming_content
        first_chunk = await anext(stream)
        text_first = first_chunk.decode("utf-8") if isinstance(first_chunk, bytes) else first_chunk
        assert "event: connected" in text_first

        # Publicar un evento en tiempo real y recibirlo por SSE
        publish_inbox_event(org.id, "message.created", {"conversacion_id": 77, "mensaje_id": 88})
        second_chunk = await asyncio.wait_for(anext(stream), timeout=3.0)
        text_second = second_chunk.decode("utf-8") if isinstance(second_chunk, bytes) else second_chunk
        assert "event: message.created" in text_second
        assert '"conversacion_id": 77' in text_second

        # Filtro de visibilidad: asesor2 NO recibe evento de asesor1, pero SÍ recibe mención propia
        req_a2 = rf.get(f"/api/inbox/stream/?token={access_asesor2}&max_events=1&heartbeat=5")
        resp_a2 = await inbox_sse_stream_view(req_a2)
        assert resp_a2.status_code == 200
        stream_a2 = resp_a2.streaming_content
        _ = await anext(stream_a2)  # connected
        publish_inbox_event(
            org.id,
            "message.created",
            {"conversacion_id": 91, "asignado_a_id": asesor1.id, "departamento_id": None},
        )
        publish_inbox_event(
            org.id,
            "note.created",
            {
                "conversacion_id": 91,
                "asignado_a_id": asesor1.id,
                "mencionados_ids": [asesor2.id],
            },
        )
        chunk_a2 = await asyncio.wait_for(anext(stream_a2), timeout=3.0)
        text_a2 = chunk_a2.decode("utf-8") if isinstance(chunk_a2, bytes) else chunk_a2
        assert "event: note.created" in text_a2

    asyncio.run(_run())


@pytest.mark.django_db
def test_media_upload_validation_and_whatsapp_24h_block_via_api(inbox_env):
    admin = inbox_env["admin"]
    ch = inbox_env["channel"]
    conv = Conversation.objects.create(
        organizacion=inbox_env["org"],
        canal=ch,
        contacto_external_id="50370009999",
        contacto_nombre="Contacto Media",
        ultima_interaccion_entrante_en=timezone.now() - timedelta(hours=1),
    )
    client = _client(admin)

    # PNG válido -> 201
    ok_png = client.post(
        f"/api/inbox/conversaciones/{conv.id}/mensajes/",
        {"tipo": "image", "contenido": "Afiche evento", "archivo": _make_png()},
        format="multipart",
    )
    assert ok_png.status_code == 201

    # PDF válido -> 201
    good_pdf = SimpleUploadedFile("guia.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", content_type="application/pdf")
    ok_pdf = client.post(
        f"/api/inbox/conversaciones/{conv.id}/mensajes/",
        {"tipo": "document", "contenido": "Guía", "archivo": good_pdf},
        format="multipart",
    )
    assert ok_pdf.status_code == 201

    # Rechazar SVG malicioso
    svg = SimpleUploadedFile("bad.svg", b"<svg onload=alert(1)></svg>", content_type="image/svg+xml")
    assert (
        client.post(
            f"/api/inbox/conversaciones/{conv.id}/mensajes/",
            {"tipo": "image", "archivo": svg},
            format="multipart",
        ).status_code
        == 400
    )

    # Rechazar PDF falsificado (sin firma %PDF-)
    fake_pdf = SimpleUploadedFile("fake.pdf", b"<html>not a pdf</html>", content_type="application/pdf")
    assert (
        client.post(
            f"/api/inbox/conversaciones/{conv.id}/mensajes/",
            {"tipo": "document", "archivo": fake_pdf},
            format="multipart",
        ).status_code
        == 400
    )

    # Expirar ventana 24h -> texto libre bloqueado (400), plantilla permitida (201)
    conv.ultima_interaccion_entrante_en = timezone.now() - timedelta(hours=30)
    conv.save(update_fields=["ultima_interaccion_entrante_en"])

    blocked = client.post(
        f"/api/inbox/conversaciones/{conv.id}/mensajes/",
        {"tipo": "text", "contenido": "Hola fuera de ventana"},
        format="json",
    )
    assert blocked.status_code == 400
    assert "ventana_24h" in blocked.data["errors"]

    allowed_tpl = client.post(
        f"/api/inbox/conversaciones/{conv.id}/mensajes/",
        {
            "tipo": "template",
            "contenido": "recordatorio_actividad",
            "metadata": {"template_name": "recordatorio_actividad", "language_code": "es"},
        },
        format="json",
    )
    assert allowed_tpl.status_code == 201


@pytest.mark.django_db
def test_internal_notes_with_mentions_and_quick_replies(inbox_env):
    admin = inbox_env["admin"]
    asesor1 = inbox_env["asesor1"]
    asesor2 = inbox_env["asesor2"]
    conv = Conversation.objects.create(
        organizacion=inbox_env["org"],
        canal=inbox_env["channel"],
        contacto_external_id="50371112222",
        contacto_nombre="Sofía Voluntaria",
    )

    # Nota interna con @mención por correo y handle
    res_note = _client(admin).post(
        f"/api/inbox/conversaciones/{conv.id}/notas/",
        {"contenido": "Por favor @ana@ong.org y @luis revisen este caso prioritario."},
        format="json",
    )
    assert res_note.status_code == 201
    mentioned_ids = {m["id"] for m in res_note.data["menciones_detalle"]}
    assert mentioned_ids == {asesor1.id, asesor2.id}
    assert InternalNote.objects.filter(conversacion=conv).count() == 1

    # Respuestas rápidas: Admin crea, Asesor no puede crear pero sí renderizar
    assert (
        _client(asesor1)
        .post(
            "/api/inbox/respuestas-rapidas/",
            {"atajo": "/saludo", "titulo": "Saludo", "contenido": "Hola"},
            format="json",
        )
        .status_code
        == 403
    )

    qr_res = _client(admin).post(
        "/api/inbox/respuestas-rapidas/",
        {
            "atajo": "/bienvenida",
            "titulo": "Saludo ONG",
            "contenido": "Hola {{contacto_nombre}}, te atiende {{asesor_nombre}} de {{organizacion}}.",
            "categoria": "General",
        },
        format="json",
    )
    assert qr_res.status_code == 201
    assert qr_res.data["atajo"] == "bienvenida"

    render_res = _client(asesor1).post(
        f"/api/inbox/respuestas-rapidas/{qr_res.data['id']}/render/",
        {"conversacion_id": conv.id},
        format="json",
    )
    assert render_res.status_code == 200
    assert "Sofía Voluntaria" in render_res.data["contenido_renderizado"]
    assert "Ana Asesora" in render_res.data["contenido_renderizado"]
    assert QuickReply.objects.get(id=qr_res.data["id"]).usos_count == 1


@pytest.mark.django_db
def test_acd_assignment_menos_carga_and_round_robin(inbox_env):
    org = inbox_env["org"]
    dep = inbox_env["dep"]
    ch = inbox_env["channel"]
    admin = inbox_env["admin"]
    asesor1 = inbox_env["asesor1"]
    asesor2 = inbox_env["asesor2"]

    # Regla ACD menor carga en el departamento
    rule = ACDRule.objects.create(
        organizacion=org,
        nombre="ACD Atención Social",
        departamento=dep,
        estrategia=ACDRule.Estrategia.MENOS_CARGA,
        max_conversaciones_por_asesor=10,
        solo_en_servicio=True,
    )

    # Dar 1 conversación abierta a asesor1 para que asesor2 tenga menos carga
    Conversation.objects.create(
        organizacion=org,
        canal=ch,
        departamento=dep,
        asignado_a=asesor1,
        contacto_external_id="50370000001",
    )

    c_new = Conversation.objects.create(
        organizacion=org,
        canal=ch,
        departamento=dep,
        contacto_external_id="50370000002",
    )
    # Asesor sin permiso asignar -> 403
    assert (
        _client(asesor1)
        .post(f"/api/inbox/conversaciones/{c_new.id}/asignar/", {"automatico": True}, format="json")
        .status_code
        == 403
    )

    # Admin ejecuta ACD -> elige asesor2 (menor carga)
    res_acd = _client(admin).post(
        f"/api/inbox/conversaciones/{c_new.id}/asignar/",
        {"automatico": True},
        format="json",
    )
    assert res_acd.status_code == 200
    assert res_acd.data["asignado_a"] == asesor2.id

    # Cambiar a round_robin y verificar alternancia
    rule.estrategia = ACDRule.Estrategia.ROUND_ROBIN
    rule.ultimo_asesor_asignado_id = asesor1.id
    rule.save()

    c_rr1 = Conversation.objects.create(
        organizacion=org, canal=ch, departamento=dep, contacto_external_id="50370000003"
    )
    c_rr2 = Conversation.objects.create(
        organizacion=org, canal=ch, departamento=dep, contacto_external_id="50370000004"
    )
    r1 = _client(admin).post(
        f"/api/inbox/conversaciones/{c_rr1.id}/asignar/", {"automatico": True}, format="json"
    )
    r2 = _client(admin).post(
        f"/api/inbox/conversaciones/{c_rr2.id}/asignar/", {"automatico": True}, format="json"
    )
    assert r1.data["asignado_a"] == asesor2.id
    assert r2.data["asignado_a"] == asesor1.id


@pytest.mark.django_db
def test_bot_pause_auto_replies_sla_breach_and_visibility(inbox_env):
    org = inbox_env["org"]
    ch = inbox_env["channel"]
    admin = inbox_env["admin"]
    asesor1 = inbox_env["asesor1"]
    asesor2 = inbox_env["asesor2"]

    ch.mensaje_bienvenida = "¡Hola! Bienvenido a nuestra ONG."
    ch.save(update_fields=["mensaje_bienvenida"])

    conv = Conversation.objects.create(
        organizacion=org,
        canal=ch,
        asignado_a=asesor1,
        contacto_external_id="50378887777",
        contacto_nombre="Roberto",
        sla_primera_respuesta_vence_en=timezone.now() - timedelta(minutes=10),
    )

    # Visibilidad: asesor2 NO ve la conversación asignada a asesor1; asesor1 y admin SÍ
    assert _client(asesor2).get(f"/api/inbox/conversaciones/{conv.id}/").status_code == 404
    detail = _client(asesor1).get(f"/api/inbox/conversaciones/{conv.id}/")
    assert detail.status_code == 200
    assert detail.data["sla_estado"]["estado"] == "incumplido"

    # Pausar y reanudar bot
    r_pause = _client(asesor1).post(
        f"/api/inbox/conversaciones/{conv.id}/pausar-bot/",
        {"minutos": 60, "motivo": "Atención humana directa"},
        format="json",
    )
    assert r_pause.status_code == 200
    assert r_pause.data["bot_pausado"] is True
    assert r_pause.data["bot_pausado_activo"] is True

    r_resume = _client(asesor1).post(f"/api/inbox/conversaciones/{conv.id}/reanudar-bot/")
    assert r_resume.status_code == 200
    assert r_resume.data["bot_pausado"] is False

    # Resumen KPIs
    res_kpi = _client(admin).get("/api/inbox/conversaciones/resumen/")
    assert res_kpi.status_code == 200
    assert res_kpi.data["abiertas"] >= 1
    assert res_kpi.data["sla_incumplido"] >= 1


@pytest.mark.django_db
def test_inbox_health_checks_db_and_procrastinate_migration(inbox_env):
    anon = _client()

    # Sin tabla procrastinate_jobs -> database ok, procrastinate not_migrated, status degraded
    r1 = anon.get("/api/inbox/health/")
    assert r1.status_code == 200
    assert r1.data["database"] == "ok"
    assert r1.data["procrastinate"] == "not_migrated"
    assert r1.data["status"] == "degraded"

    # Con tabla procrastinate_jobs presente -> procrastinate migrated, status ok
    with patch.object(
        connection.introspection,
        "table_names",
        return_value=["core_user", "inbox_conversation", "procrastinate_jobs"],
    ):
        r2 = anon.get("/api/inbox/health/")
        assert r2.status_code == 200
        assert r2.data["database"] == "ok"
        assert r2.data["procrastinate"] == "migrated"
        assert r2.data["status"] == "ok"


@pytest.mark.django_db
def test_marcar_sla_vencidos_marca_y_emite_una_sola_vez(inbox_env, monkeypatch):
    from apps.inbox import services

    eventos = []
    monkeypatch.setattr(
        services, "publish_inbox_event", lambda org_id, tipo, data: eventos.append((tipo, data))
    )
    conv = Conversation.objects.create(
        organizacion=inbox_env["org"],
        canal=inbox_env["channel"],
        asignado_a=inbox_env["asesor1"],
        contacto_external_id="50370001111",
        sla_primera_respuesta_vence_en=timezone.now() - timedelta(minutes=5),
    )
    assert services.marcar_sla_vencidos() == 1
    conv.refresh_from_db()
    assert conv.sla_incumplido is True
    assert eventos[0][0] == "conversation.sla_breached"
    assert eventos[0][1]["asignado_a_id"] == inbox_env["asesor1"].id
    assert services.marcar_sla_vencidos() == 0
    assert len(eventos) == 1
