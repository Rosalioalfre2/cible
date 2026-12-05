import json
from datetime import timedelta

import httpx
import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.channels.adapters import send_outbound_message
from apps.channels.evolution import EvolutionAPIClient
from apps.channels.meta import compute_meta_hmac_signature
from apps.channels.models import Channel, OutboundCapture, WebhookEventLog
from apps.channels.whatsapp_window import WhatsAppWindowExpiredError, validate_whatsapp_window
from apps.core.models import Organization, Role, SecurityAuditLog, User
from apps.inbox.models import Conversation, Message


@pytest.fixture
def env(db):
    cache.clear()
    call_command("seed_permisos")
    org = Organization.objects.first()
    admin_role = Role.objects.get(organizacion=org, nombre="Administrador")
    asesor_role = Role.objects.get(organizacion=org, nombre="Asesor de Atención")

    admin = User.objects.create_user(
        email="admin.ch@ong.org",
        password="AdminPassword2026!",
        nombre_completo="Admin Canales",
        organizacion=org,
        rol=admin_role,
    )
    asesor = User.objects.create_user(
        email="asesor.ch@ong.org",
        password="AsesorPassword2026!",
        nombre_completo="Asesor Canales",
        organizacion=org,
        rol=asesor_role,
    )
    return {"org": org, "admin": admin, "asesor": asesor}


def _client(user: User | None = None) -> APIClient:
    c = APIClient()
    if user is not None:
        c.force_authenticate(user=user)
    return c


@pytest.mark.django_db
def test_channel_crud_encrypted_credentials_and_rbac(env):
    admin_client = _client(env["admin"])
    asesor_client = _client(env["asesor"])

    # Asesor no puede crear canales
    denied = asesor_client.post(
        "/api/channels/canales/",
        {"nombre": "WA Hacker", "tipo": "whatsapp_cloud"},
        format="json",
    )
    assert denied.status_code == 403

    # Admin crea canal con credenciales cifradas
    res = admin_client.post(
        "/api/channels/canales/",
        {
            "nombre": "WhatsApp Principal",
            "tipo": "whatsapp_cloud",
            "external_id": "1092837465",
            "numero_telefono": "+50370001111",
            "access_token": "EAAG-secret-meta-token-998877",
            "app_secret": "meta-app-secret-12345678",
            "verify_token": "verify-ong-2026-secret",
        },
        format="json",
    )
    assert res.status_code == 201
    data = res.data
    assert "access_token" not in data
    assert "app_secret" not in data
    assert "verify_token" not in data
    assert data["tiene_access_token"] is True
    assert data["access_token_masked"] == "EAAG••••8877"
    assert data["app_secret_masked"] == "meta••••5678"

    ch = Channel.objects.get(id=data["id"])
    # Verificación directa en BD: valor cifrado != texto plano
    assert ch._access_token_enc != "EAAG-secret-meta-token-998877"
    assert ch.access_token == "EAAG-secret-meta-token-998877"
    assert ch.app_secret == "meta-app-secret-12345678"
    assert ch.verify_token == "verify-ong-2026-secret"

    # Asesor sí puede ver canales
    assert asesor_client.get("/api/channels/canales/").status_code == 200

    # Aislamiento multi-organización
    other_org = Organization.objects.create(nombre="Otra ONG", nombre_corto="Otra")
    other_ch = Channel.objects.create(
        organizacion=other_org, nombre="Canal Ajeno", tipo=Channel.TipoCanal.WEBCHAT
    )
    assert admin_client.get(f"/api/channels/canales/{other_ch.id}/").status_code == 404


@pytest.mark.django_db
def test_meta_webhook_challenge_and_hmac_verification(env):
    ch = Channel(
        organizacion=env["org"],
        nombre="WA Oficial",
        tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
        external_id="phone_12345",
    )
    ch.access_token = "EAAG-live-token"
    ch.app_secret = "super-meta-secret-key"
    ch.verify_token = "ong-verify-token"
    ch.save()

    anon = _client()

    # Challenge válido
    ok = anon.get(
        f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
        {
            "hub.mode": "subscribe",
            "hub.verify_token": "ong-verify-token",
            "hub.challenge": "challenge_987654",
        },
    )
    assert ok.status_code == 200
    assert ok.content.decode("utf-8") == "challenge_987654"

    # Challenge inválido
    bad = anon.get(
        f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
        {
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong-token",
            "hub.challenge": "challenge_987654",
        },
    )
    assert bad.status_code == 403

    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "waba_1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"phone_number_id": "phone_12345"},
                            "contacts": [{"wa_id": "50371234567", "profile": {"name": "María López"}}],
                            "messages": [
                                {
                                    "id": "wamid.HBgLNTAzNzEyMzQ1Njc=",
                                    "from": "50371234567",
                                    "timestamp": "1733350000",
                                    "type": "text",
                                    "text": {"body": "Hola, necesito información sobre becas"},
                                    "referral": {
                                        "source_type": "ad",
                                        "ctwa_clid": "ctwa-click-123",
                                        "headline": "Campaña Educación",
                                    },
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    raw = json.dumps(payload).encode("utf-8")

    # Firma ausente / inválida -> 403 y auditoría
    bad_sig = anon.post(
        f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
        data=raw,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256="sha256=0000000000000000",
    )
    assert bad_sig.status_code == 403
    assert WebhookEventLog.objects.filter(canal=ch, firma_valida=False).exists()
    assert SecurityAuditLog.objects.filter(evento="WEBHOOK_SIGNATURE_INVALID").exists()

    # Firma HMAC válida -> 200 e ingesta
    sig = compute_meta_hmac_signature(raw, "super-meta-secret-key")
    good = anon.post(
        f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
        data=raw,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=sig,
    )
    assert good.status_code == 200
    assert good.data["ingested"] == 1

    conv = Conversation.objects.get(canal=ch, contacto_external_id="50371234567")
    assert conv.contacto_nombre == "María López"
    assert "ctwa_referral" in conv.metadata
    assert Message.objects.filter(conversacion=conv, external_message_id="wamid.HBgLNTAzNzEyMzQ1Njc=").count() == 1

    # Idempotencia: reenvío del mismo webhook no duplica mensaje
    dup = anon.post(
        f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
        data=raw,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=sig,
    )
    assert dup.status_code == 200
    assert Message.objects.filter(conversacion=conv, external_message_id="wamid.HBgLNTAzNzEyMzQ1Njc=").count() == 1


@pytest.mark.django_db
def test_instagram_comment_and_messenger_dm_webhooks(env):
    ig = Channel(
        organizacion=env["org"],
        nombre="Instagram ONG",
        tipo=Channel.TipoCanal.INSTAGRAM,
        external_id="ig_999",
    )
    ig.app_secret = "ig-secret-123"
    ig.save()

    fb = Channel(
        organizacion=env["org"],
        nombre="Facebook ONG",
        tipo=Channel.TipoCanal.MESSENGER,
        external_id="page_888",
    )
    fb.app_secret = "fb-secret-456"
    fb.save()

    anon = _client()

    ig_payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "ig_999",
                "time": 1733351000,
                "changes": [
                    {
                        "field": "comments",
                        "value": {
                            "id": "ig_comment_01",
                            "text": "Quiero ser voluntario!",
                            "from": {"id": "ig_user_55", "username": "carlos_sv"},
                            "media": {"id": "media_77"},
                        },
                    }
                ],
            }
        ],
    }
    raw_ig = json.dumps(ig_payload).encode("utf-8")
    r_ig = anon.post(
        f"/api/channels/webhooks/meta/{ig.webhook_public_token}/",
        data=raw_ig,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(raw_ig, "ig-secret-123"),
    )
    assert r_ig.status_code == 200
    assert r_ig.data["ingested"] == 1
    ig_msg = Message.objects.get(external_message_id="ig_comment_01")
    assert ig_msg.tipo == Message.TipoMensaje.COMMENT
    assert ig_msg.metadata["media_id"] == "media_77"

    fb_payload = {
        "object": "page",
        "entry": [
            {
                "id": "page_888",
                "messaging": [
                    {
                        "sender": {"id": "psid_777"},
                        "recipient": {"id": "page_888"},
                        "timestamp": 1733352000000,
                        "message": {"mid": "m_fb_001", "text": "Hola desde Messenger"},
                    }
                ],
            }
        ],
    }
    raw_fb = json.dumps(fb_payload).encode("utf-8")
    r_fb = anon.post(
        f"/api/channels/webhooks/meta/{fb.webhook_public_token}/",
        data=raw_fb,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(raw_fb, "fb-secret-456"),
    )
    assert r_fb.status_code == 200
    assert Message.objects.filter(external_message_id="m_fb_001").exists()


@pytest.mark.django_db
def test_evolution_client_qr_and_hmac_webhook(env):
    admin_client = _client(env["admin"])
    ch = Channel(
        organizacion=env["org"],
        nombre="WhatsApp QR Voluntarios",
        tipo=Channel.TipoCanal.WHATSAPP_QR,
        external_id="voluntarios_inst",
        api_base_url="http://evolution.local:8080",
    )
    ch.access_token = "evo-api-key-999"
    ch.app_secret = "evo-hmac-secret-777"
    ch.save()

    # Conectar QR en modo captura retorna PNG data URL
    with override_settings(OUTBOUND_MODE="captura"):
        qr_res = admin_client.post(f"/api/channels/canales/{ch.id}/conectar-qr/")
        assert qr_res.status_code == 200
        assert qr_res.data["captured"] is True
        assert qr_res.data["qr_data_url"].startswith("data:image/png;base64,")
        ch.refresh_from_db()
        assert ch.estado == Channel.EstadoConexion.PENDIENTE_QR

    # Cliente Evolution HTTP real con MockTransport
    seen_requests: list[tuple[str, str, str]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append((request.method, str(request.url), request.headers.get("apikey", "")))
        if request.url.path.endswith("/connectionState/voluntarios_inst"):
            return httpx.Response(200, json={"instance": {"state": "open"}})
        if request.url.path.endswith("/connect/voluntarios_inst"):
            return httpx.Response(200, json={"base64": "AAAA", "pairingCode": "ABCD-1234"})
        return httpx.Response(200, json={"status": "ok"})

    mock_http = httpx.Client(transport=httpx.MockTransport(_handler))
    evo = EvolutionAPIClient(ch, http_client=mock_http)
    st = evo.get_connection_state()
    assert st["estado"] == Channel.EstadoConexion.CONECTADO
    qr = evo.fetch_qr_code()
    assert qr["pairing_code"] == "ABCD-1234"
    assert all(apikey == "evo-api-key-999" for _, _, apikey in seen_requests)

    # Webhook Evolution con HMAC obligatorio
    anon = _client()
    evo_payload = {
        "event": "messages.upsert",
        "instance": "voluntarios_inst",
        "data": {
            "key": {"remoteJid": "50379998888@s.whatsapp.net", "fromMe": False, "id": "EVO_MSG_01"},
            "pushName": "Pedro QR",
            "messageTimestamp": 1733353000,
            "message": {"conversation": "Hola desde WhatsApp QR"},
        },
    }
    raw = json.dumps(evo_payload).encode("utf-8")

    # Sin firma -> 403
    assert (
        anon.post(
            f"/api/channels/webhooks/evolution/{ch.webhook_public_token}/",
            data=raw,
            content_type="application/json",
        ).status_code
        == 403
    )

    # Con firma válida -> 200
    sig = compute_meta_hmac_signature(raw, "evo-hmac-secret-777")
    ok = anon.post(
        f"/api/channels/webhooks/evolution/{ch.webhook_public_token}/",
        data=raw,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=sig,
    )
    assert ok.status_code == 200
    assert ok.data["ingested"] == 1
    assert Message.objects.filter(external_message_id="EVO_MSG_01", contenido="Hola desde WhatsApp QR").exists()

    # Evento connection.update actualiza estado del canal
    conn_payload = {"event": "connection.update", "data": {"state": "open"}}
    raw_conn = json.dumps(conn_payload).encode("utf-8")
    r_conn = anon.post(
        f"/api/channels/webhooks/evolution/{ch.webhook_public_token}/",
        data=raw_conn,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(raw_conn, "evo-hmac-secret-777"),
    )
    assert r_conn.status_code == 200
    ch.refresh_from_db()
    assert ch.estado == Channel.EstadoConexion.CONECTADO


@pytest.mark.django_db
def test_evolution_webhook_acepta_cabecera_secreta_sin_hmac(env):
    from apps.channels.evolution import evolution_webhook_secret

    ch = Channel.objects.create(
        organizacion=env["org"],
        nombre="WA QR cabecera",
        tipo=Channel.TipoCanal.WHATSAPP_QR,
        external_id="cabecera_inst",
    )
    raw = json.dumps({"event": "connection.update", "data": {"state": "open"}}).encode()
    url = f"/api/channels/webhooks/evolution/{ch.webhook_public_token}/"
    anon = _client()

    mala = anon.post(url, data=raw, content_type="application/json", HTTP_X_WEBHOOK_SECRET="x")
    assert mala.status_code == 403
    buena = anon.post(
        url,
        data=raw,
        content_type="application/json",
        HTTP_X_WEBHOOK_SECRET=evolution_webhook_secret(ch),
    )
    assert buena.status_code == 200


@pytest.mark.django_db
def test_webhook_body_size_limit_and_rate_throttle(env):
    ch = Channel(
        organizacion=env["org"],
        nombre="WA Limite",
        tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
        external_id="phone_lim",
    )
    ch.app_secret = "secret-lim"
    ch.save()
    anon = _client()

    # Límite de tamaño de body -> 413
    with override_settings(WEBHOOK_MAX_BODY_BYTES=128):
        big_payload = json.dumps({"object": "whatsapp_business_account", "padding": "x" * 300}).encode("utf-8")
        res_413 = anon.post(
            f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
            data=big_payload,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(big_payload, "secret-lim"),
        )
        assert res_413.status_code == 413

    # Rate limit por throttle -> 429
    from apps.channels.throttles import WebhookRateThrottle

    cache.clear()
    orig_rate = WebhookRateThrottle.default_rate
    WebhookRateThrottle.default_rate = "2/minute"
    try:
        small = json.dumps({"object": "whatsapp_business_account", "entry": []}).encode("utf-8")
        sig = compute_meta_hmac_signature(small, "secret-lim")
        r1 = anon.post(
            f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
            data=small,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=sig,
        )
        r2 = anon.post(
            f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
            data=small,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=sig,
        )
        r3 = anon.post(
            f"/api/channels/webhooks/meta/{ch.webhook_public_token}/",
            data=small,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=sig,
        )
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429
    finally:
        WebhookRateThrottle.default_rate = orig_rate
        cache.clear()


@pytest.mark.django_db
def test_outbound_adapters_captura_vs_live_and_whatsapp_24h_window(env):
    ch = Channel(
        organizacion=env["org"],
        nombre="WA Salida",
        tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
        external_id="phone_out_1",
    )
    ch.access_token = "EAAG-out-token"
    ch.save()

    # En modo captura NO hace HTTP y guarda en OutboundCapture
    with override_settings(OUTBOUND_MODE="captura"):
        result = send_outbound_message(
            channel=ch,
            recipient="50370002222",
            message_type="text",
            content="Mensaje en modo seguro",
        )
        assert result.success is True
        assert result.captured is True
        cap = OutboundCapture.objects.get(id=result.capture_id)
        assert cap.modo == OutboundCapture.Modo.CAPTURA
        assert cap.estado == OutboundCapture.Estado.CAPTURADO
        assert cap.payload["text"]["body"] == "Mensaje en modo seguro"

    # API de capturas accesible para Admin, bloqueada para Asesor
    assert _client(env["admin"]).get("/api/channels/capturas/").status_code == 200
    assert _client(env["asesor"]).get("/api/channels/capturas/").status_code == 403

    # En modo live envía HTTP real (probado con MockTransport)
    def _live_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        assert body["to"] == "50370002222"
        return httpx.Response(200, json={"messages": [{"id": "wamid.LIVE.001"}]})

    mock_http = httpx.Client(transport=httpx.MockTransport(_live_handler))
    with override_settings(OUTBOUND_MODE="live"):
        live_res = send_outbound_message(
            channel=ch,
            recipient="50370002222",
            message_type="text",
            content="Mensaje live",
            http_client=mock_http,
        )
        assert live_res.success is True
        assert live_res.captured is False
        assert live_res.external_message_id == "wamid.LIVE.001"

    # Ventana 24h WhatsApp Cloud API
    now = timezone.now()
    # Dentro de 24h -> permitido
    st_open = validate_whatsapp_window(ch, now - timedelta(hours=2), "text", now=now)
    assert st_open["abierta"] is True

    # Fuera de 24h -> texto libre rechazado, plantilla permitida
    with pytest.raises(WhatsAppWindowExpiredError):
        validate_whatsapp_window(ch, now - timedelta(hours=25), "text", now=now)

    st_tpl = validate_whatsapp_window(ch, now - timedelta(hours=25), "template", now=now)
    assert st_tpl["abierta"] is False
    assert st_tpl["requiere_plantilla"] is True


@pytest.mark.django_db
def test_webchat_public_send_and_fetch(env):
    ch = Channel.objects.create(
        organizacion=env["org"],
        nombre="Chat Web Institucional",
        tipo=Channel.TipoCanal.WEBCHAT,
    )
    anon = _client()
    r_post = anon.post(
        f"/api/channels/webhooks/webchat/{ch.webhook_public_token}/mensaje/",
        {"session_id": "sess_abc_123", "nombre": "Visitante Web", "contenido": "Hola desde la web"},
        format="json",
    )
    assert r_post.status_code == 201
    assert r_post.data["conversacion_id"] is not None

    r_get = anon.get(
        f"/api/channels/webhooks/webchat/{ch.webhook_public_token}/mensajes/",
        {"session_id": "sess_abc_123"},
    )
    assert r_get.status_code == 200
    assert len(r_get.data["mensajes"]) == 1
    assert r_get.data["mensajes"][0]["contenido"] == "Hola desde la web"
