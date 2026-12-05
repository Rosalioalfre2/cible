import json
import socketserver
import threading
from email.message import EmailMessage

import httpx
import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from apps.channels.adapters import send_outbound_message
from apps.channels.email import (
    fetch_imap_emails,
    ingest_raw_email,
    make_unsubscribe_token,
    send_email_outbound,
    test_email_account_connection,
)
from apps.channels.models import (
    Channel,
    EmailAccount,
    OutboundCapture,
    WebhookEventLog,
)
from apps.contacts.models import Contact, HabeasDataRecord
from apps.core.models import Department, Organization, Role, SecurityAuditLog, User
from apps.inbox.models import Conversation, Message

# ---------------------------------------------------------------------------
# Servidores TCP simulados IMAP4 y SMTP en memoria para pruebas reales stdlib
# ---------------------------------------------------------------------------


class _SimulatedIMAPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True

    def __init__(self, messages_by_uid: dict[int, bytes], expected_user: str, expected_pass: str):
        self.messages_by_uid = dict(messages_by_uid)
        self.expected_user = expected_user
        self.expected_pass = expected_pass
        super().__init__(("127.0.0.1", 0), _SimulatedIMAPHandler)


class _SimulatedIMAPHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"* OK Simulated IMAP4rev1 ready\r\n")
        self.wfile.flush()
        while True:
            raw_line = self.rfile.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            parts = line.split(" ", 2)
            tag = parts[0]
            cmd = parts[1].upper() if len(parts) > 1 else ""
            rest = parts[2] if len(parts) > 2 else ""

            if cmd == "CAPABILITY":
                self.wfile.write(b"* CAPABILITY IMAP4rev1\r\n")
                self.wfile.write(f"{tag} OK CAPABILITY completed\r\n".encode())
            elif cmd == "LOGIN":
                if self.server.expected_user in rest and self.server.expected_pass in rest:
                    self.wfile.write(f"{tag} OK LOGIN completed\r\n".encode())
                else:
                    self.wfile.write(f"{tag} NO Invalid credentials\r\n".encode())
            elif cmd in ("SELECT", "EXAMINE"):
                count = len(self.server.messages_by_uid)
                self.wfile.write(f"* {count} EXISTS\r\n".encode())
                self.wfile.write(f"{tag} OK [READ-ONLY] SELECT completed\r\n".encode())
            elif cmd == "NOOP":
                self.wfile.write(f"{tag} OK NOOP completed\r\n".encode())
            elif cmd == "UID":
                sub = rest.split(" ", 1)
                subcmd = sub[0].upper()
                subargs = sub[1] if len(sub) > 1 else ""
                if subcmd == "SEARCH":
                    uids = sorted(self.server.messages_by_uid.keys())
                    uid_str = " ".join(str(u) for u in uids)
                    self.wfile.write(f"* SEARCH {uid_str}\r\n".encode())
                    self.wfile.write(f"{tag} OK UID SEARCH completed\r\n".encode())
                elif subcmd == "FETCH":
                    uid_token = subargs.split(" ", 1)[0].strip()
                    uid_num = int(uid_token) if uid_token.isdigit() else -1
                    payload = self.server.messages_by_uid.get(uid_num)
                    if payload is not None:
                        header = f"* 1 FETCH (UID {uid_num} RFC822 {{{len(payload)}}}\r\n".encode()
                        self.wfile.write(header + payload + b")\r\n")
                        self.wfile.write(f"{tag} OK UID FETCH completed\r\n".encode())
                    else:
                        self.wfile.write(f"{tag} NO Message not found\r\n".encode())
                else:
                    self.wfile.write(f"{tag} OK UID completed\r\n".encode())
            elif cmd == "LOGOUT":
                self.wfile.write(b"* BYE Logging out\r\n")
                self.wfile.write(f"{tag} OK LOGOUT completed\r\n".encode())
                self.wfile.flush()
                break
            else:
                self.wfile.write(f"{tag} OK {cmd} completed\r\n".encode())
            self.wfile.flush()


class _SimulatedSMTPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True

    def __init__(self):
        self.received_messages: list[dict] = []
        super().__init__(("127.0.0.1", 0), _SimulatedSMTPHandler)


class _SimulatedSMTPHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 simulated.smtp.local ESMTP ready\r\n")
        self.wfile.flush()
        mail_from = ""
        rcpt_to: list[str] = []
        while True:
            raw_line = self.rfile.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8", errors="replace").strip()
            upper = line.upper()
            if upper.startswith("EHLO") or upper.startswith("HELO"):
                self.wfile.write(b"250-simulated.smtp.local\r\n250-AUTH PLAIN LOGIN\r\n250 SIZE 26214400\r\n")
            elif upper.startswith("AUTH PLAIN"):
                self.wfile.write(b"235 Authentication successful\r\n")
            elif upper.startswith("AUTH LOGIN"):
                self.wfile.write(b"334 VXNlcm5hbWU6\r\n")
                self.wfile.flush()
                self.rfile.readline()
                self.wfile.write(b"334 UGFzc3dvcmQ6\r\n")
                self.wfile.flush()
                self.rfile.readline()
                self.wfile.write(b"235 Authentication successful\r\n")
            elif upper.startswith("MAIL FROM:"):
                mail_from = line[10:].strip()
                rcpt_to = []
                self.wfile.write(b"250 OK\r\n")
            elif upper.startswith("RCPT TO:"):
                rcpt_to.append(line[8:].strip())
                self.wfile.write(b"250 OK\r\n")
            elif upper == "DATA":
                self.wfile.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                self.wfile.flush()
                data_lines: list[bytes] = []
                while True:
                    dline = self.rfile.readline()
                    if not dline or dline in (b".\r\n", b".\n"):
                        break
                    data_lines.append(dline)
                self.server.received_messages.append(
                    {"from": mail_from, "to": rcpt_to, "raw": b"".join(data_lines)}
                )
                self.wfile.write(b"250 Message accepted\r\n")
            elif upper == "NOOP":
                self.wfile.write(b"250 OK\r\n")
            elif upper == "QUIT":
                self.wfile.write(b"221 Bye\r\n")
                self.wfile.flush()
                break
            else:
                self.wfile.write(b"250 OK\r\n")
            self.wfile.flush()


def _make_raw_email(
    *,
    sender: str,
    to: str,
    subject: str,
    message_id: str,
    body_text: str = "",
    body_html: str = "",
    in_reply_to: str = "",
    references: str = "",
    cc: str = "",
    extra_headers: dict[str, str] | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
) -> bytes:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    if cc:
        msg["Cc"] = cc
    msg["Subject"] = subject
    msg["Message-ID"] = message_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = references
    for k, v in (extra_headers or {}).items():
        msg[k] = v

    msg.set_content(body_text or "Cuerpo de prueba")
    if body_html:
        msg.add_alternative(body_html, subtype="html")
    for fname, data, mime in attachments or []:
        maintype, _, subtype = mime.partition("/")
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=fname)
    return msg.as_bytes()


@pytest.fixture
def env(db):
    cache.clear()
    call_command("seed_permisos")
    org = Organization.objects.first()
    admin_role = Role.objects.get(organizacion=org, nombre="Administrador")
    asesor_role = Role.objects.get(organizacion=org, nombre="Asesor de Atención")
    dept, _ = Department.objects.get_or_create(organizacion=org, nombre="Alianzas")

    admin = User.objects.create_user(
        email="admin.mail@ong.org",
        password="AdminPassword2026!",
        nombre_completo="Admin Correo",
        organizacion=org,
        rol=admin_role,
    )
    asesor = User.objects.create_user(
        email="asesor.mail@ong.org",
        password="AsesorPassword2026!",
        nombre_completo="Asesor Correo",
        organizacion=org,
        rol=asesor_role,
    )
    return {"org": org, "admin": admin, "asesor": asesor, "dept": dept}


def _client(user: User | None = None) -> APIClient:
    c = APIClient()
    if user is not None:
        c.force_authenticate(user=user)
    return c


# ---------------------------------------------------------------------------
# 1. Correo: CRUD, cifrado y permisos RBAC
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_email_account_crud_encrypted_credentials_and_rbac(env):
    admin_client = _client(env["admin"])
    asesor_client = _client(env["asesor"])

    # Asesor puede ver pero NO crear cuentas de correo
    list_res = asesor_client.get("/api/channels/correo/cuentas/")
    assert list_res.status_code == 200
    denied = asesor_client.post(
        "/api/channels/correo/cuentas/",
        {"direccion_correo": "hack@ong.org", "proveedor": "imap_smtp"},
        format="json",
    )
    assert denied.status_code == 403

    # Admin crea cuenta de correo y se auto-crea el Channel tipo="email"
    secret_pass = "SuperSecret-IMAP-Pass-2026!"
    res = admin_client.post(
        "/api/channels/correo/cuentas/",
        {
            "nombre_canal": "Correo Alianzas",
            "departamento_default": env["dept"].id,
            "proveedor": "imap_smtp",
            "direccion_correo": "alianzas@ong.org",
            "nombre_remitente": "Alianzas ONG",
            "imap_host": "imap.ong.org",
            "imap_port": 993,
            "smtp_host": "smtp.ong.org",
            "smtp_port": 587,
            "usuario": "alianzas@ong.org",
            "password": secret_pass,
            "limite_diario": 200,
            "firma_texto": "Equipo de Alianzas ONG",
        },
        format="json",
    )
    assert res.status_code == 201, res.data
    body = res.data
    assert "password" not in body
    assert secret_pass not in json.dumps(body)
    assert body["tiene_password"] is True
    assert body["password_masked"].startswith("Supe")

    acc = EmailAccount.objects.get(id=body["id"])
    assert acc.canal.tipo == Channel.TipoCanal.EMAIL
    assert acc._password_enc != secret_pass
    assert acc.password == secret_pass

    # Probar conexión en modo captura no guarda mensajes
    with override_settings(OUTBOUND_MODE="captura"):
        test_res = admin_client.post(f"/api/channels/correo/cuentas/{acc.id}/probar/")
    assert test_res.status_code == 200
    assert test_res.data["ok"] is True
    assert Message.objects.count() == 0


# ---------------------------------------------------------------------------
# 2. Correo: IMAP simulado — hilo, adjunto, duplicado, bounce, auto-reply, spam
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_email_imap_simulated_threading_attachments_duplicates_and_bounces(env, tmp_path):
    channel = Channel.objects.create(
        organizacion=env["org"],
        nombre="Correo Donantes",
        tipo=Channel.TipoCanal.EMAIL,
        external_id="donantes@ong.org",
    )

    msg_1 = _make_raw_email(
        sender="Donante Ana <ana@aliado.org>",
        to="donantes@ong.org",
        cc="equipo@aliado.org",
        subject="Donacion anual 2026",
        message_id="<msg-101@aliado.org>",
        body_text="Hola, adjunto comprobante.",
        body_html=(
            '<div><script>alert("xss")</script>'
            '<img src="https://tracker.evil/pixel.gif" alt="pixel" />'
            '<p onclick="evil()">Hola <strong>ONG</strong></p></div>'
        ),
        attachments=[
            ("comprobante.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", "application/pdf"),
            ("malware.exe", b"MZ\x90\x00", "application/octet-stream"),
        ],
    )
    # Hilo por In-Reply-To
    msg_2 = _make_raw_email(
        sender="Donante Ana <ana@aliado.org>",
        to="donantes@ong.org",
        subject="Re: Donacion anual 2026",
        message_id="<msg-102@aliado.org>",
        in_reply_to="<msg-101@aliado.org>",
        references="<msg-101@aliado.org>",
        body_text="Agrego una aclaracion sobre el recibo.",
    )
    # Hilo sin In-Reply-To pero con asunto normalizado + mismo remitente
    msg_3 = _make_raw_email(
        sender="Donante Ana <ana@aliado.org>",
        to="donantes@ong.org",
        subject="RE: Fwd: Donacion anual 2026",
        message_id="<msg-103@aliado.org>",
        body_text="Seguimiento sin cabecera In-Reply-To.",
    )
    # Duplicado (mismo Message-ID que msg_1)
    msg_dup = _make_raw_email(
        sender="Donante Ana <ana@aliado.org>",
        to="donantes@ong.org",
        subject="Donacion anual 2026",
        message_id="<msg-101@aliado.org>",
        body_text="Duplicado exacto.",
    )
    # Bounce (MAILER-DAEMON + Return-Path vacío)
    msg_bounce = _make_raw_email(
        sender="MAILER-DAEMON@mx.aliado.org",
        to="donantes@ong.org",
        subject="Undelivered Mail Returned to Sender",
        message_id="<bounce-105@mx.aliado.org>",
        body_text="Delivery failed.",
        extra_headers={"Return-Path": "<>"},
    )
    # Auto-respuesta (Auto-Submitted + Precedence)
    msg_auto = _make_raw_email(
        sender="donante2@aliado.org",
        to="donantes@ong.org",
        subject="Fuera de oficina",
        message_id="<auto-106@aliado.org>",
        body_text="Estoy de vacaciones.",
        extra_headers={"Auto-Submitted": "auto-replied", "Precedence": "bulk"},
    )
    # Spam obvio
    msg_spam = _make_raw_email(
        sender="promo@spam.test",
        to="donantes@ong.org",
        subject="Gana dinero facil",
        message_id="<spam-107@spam.test>",
        body_text="Oferta imperdible.",
        extra_headers={"X-Spam-Flag": "YES"},
    )

    imap_server = _SimulatedIMAPServer(
        {
            101: msg_1,
            102: msg_2,
            103: msg_3,
            104: msg_dup,
            105: msg_bounce,
            106: msg_auto,
            107: msg_spam,
        },
        expected_user="donantes@ong.org",
        expected_pass="imap-secret-99",
    )
    thread = threading.Thread(target=imap_server.serve_forever, daemon=True)
    thread.start()
    try:
        account = EmailAccount.objects.create(
            organizacion=env["org"],
            canal=channel,
            proveedor=EmailAccount.Proveedor.IMAP_SMTP,
            direccion_correo="donantes@ong.org",
            imap_host="127.0.0.1",
            imap_port=imap_server.server_address[1],
            imap_use_ssl=False,
            smtp_host="127.0.0.1",
            smtp_port=2525,
            smtp_use_tls=False,
            usuario="donantes@ong.org",
        )
        account.password = "imap-secret-99"
        account.save()

        with override_settings(MEDIA_ROOT=tmp_path, OUTBOUND_MODE="captura"):
            summary = fetch_imap_emails(account)

        assert summary["ok"] is True
        assert summary["ingested"] == 3
        assert summary["duplicates"] == 1
        assert summary["ignored"] == 3
        assert summary["last_uid"] == 107

        account.refresh_from_db()
        assert account.last_uid == 107
        assert account.estado == EmailAccount.Estado.CONECTADO

        # Todos los 3 mensajes válidos quedaron agrupados en UN solo hilo (Conversation)
        convs = Conversation.objects.filter(organizacion=env["org"], canal=channel)
        assert convs.count() == 1
        conv = convs.first()
        assert conv.asunto == "Donacion anual 2026"
        assert conv.contacto_external_id == "ana@aliado.org"

        msgs = list(Message.objects.filter(conversacion=conv).order_by("id"))
        assert len(msgs) == 3

        # Verificar HTML saneado (sin script, sin onclick, imagen remota bloqueada)
        first_meta = msgs[0].metadata
        assert "<script>" not in first_meta["html_sanitizado"]
        assert "onclick" not in first_meta["html_sanitizado"]
        assert "tracker.evil" not in first_meta["html_sanitizado"]
        assert 'data-blocked-image="true"' in first_meta["html_sanitizado"]
        assert first_meta["imagenes_remotas_bloqueadas"] == 1

        # Verificar adjunto PDF aceptado y .exe rechazado
        assert len(first_meta["attachments"]) == 1
        assert first_meta["attachments"][0]["filename"] == "comprobante.pdf"
        assert len(first_meta["attachments_rechazados"]) == 1
        assert first_meta["attachments_rechazados"][0]["filename"] == "malware.exe"
        assert first_meta["cc"] == ["equipo@aliado.org"]
    finally:
        imap_server.shutdown()
        imap_server.server_close()


# ---------------------------------------------------------------------------
# 3. Correo: Salida en modo captura, hilos, List-Unsubscribe, plantillas y límite diario
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_email_outbound_captura_threading_templates_and_daily_limit(env):
    admin_client = _client(env["admin"])
    channel = Channel.objects.create(
        organizacion=env["org"],
        nombre="Correo Soporte",
        tipo=Channel.TipoCanal.EMAIL,
        external_id="soporte@ong.org",
    )
    account = EmailAccount.objects.create(
        organizacion=env["org"],
        canal=channel,
        proveedor=EmailAccount.Proveedor.IMAP_SMTP,
        direccion_correo="soporte@ong.org",
        nombre_remitente="Soporte ONG",
        imap_host="imap.inexistente.invalid",
        smtp_host="smtp.inexistente.invalid",
        limite_diario=2,
        firma_texto="Atentamente,\nSoporte ONG",
    )

    tpl_res = admin_client.post(
        "/api/channels/correo/plantillas/",
        {
            "nombre": "Bienvenida Donante",
            "asunto": "Gracias {{nombre}}",
            "cuerpo_texto": "Hola {{nombre}}, gracias por apoyar a {{organizacion}}.",
            "firma_area": "Area de Alianzas",
            "departamento": env["dept"].id,
        },
        format="json",
    )
    assert tpl_res.status_code == 201
    tpl_id = tpl_res.data["id"]
    assert "nombre" in tpl_res.data["variables"]

    # Ingestar correo inicial para tener hilo
    raw_in = _make_raw_email(
        sender="Carlos <carlos@ejemplo.org>",
        to="soporte@ong.org",
        subject="Consulta voluntariado",
        message_id="<in-201@ejemplo.org>",
        body_text="Quiero ser voluntario.",
    )
    ing = ingest_raw_email(account, raw_in)
    assert ing.status == "ingested"

    # Renderizar plantilla desde API
    render_res = admin_client.post(
        f"/api/channels/correo/plantillas/{tpl_id}/render/",
        {"conversacion_id": ing.conversation_id},
        format="json",
    )
    assert render_res.status_code == 200
    assert "Carlos" in render_res.data["cuerpo_texto"]
    assert "Area de Alianzas" in render_res.data["cuerpo_texto"]

    # Responder desde Inbox en OUTBOUND_MODE=captura (NO abre SMTP a host inexistente)
    with override_settings(OUTBOUND_MODE="captura"):
        reply_res = admin_client.post(
            f"/api/inbox/conversaciones/{ing.conversation_id}/mensajes/",
            {
                "tipo": "text",
                "contenido": "Hola Carlos, te enviamos los requisitos.",
                "metadata": {
                    "cc": ["coordinacion@ong.org"],
                    "bcc": ["archivo@ong.org"],
                    "template_id": tpl_id,
                },
            },
            format="json",
        )
    assert reply_res.status_code == 201, reply_res.data
    assert reply_res.data["estado_entrega"] == "capturado"
    assert reply_res.data["metadata"]["subject"] == "Re: Consulta voluntariado"
    assert reply_res.data["metadata"]["in_reply_to"] == "<in-201@ejemplo.org>"
    assert reply_res.data["metadata"]["cc"] == ["coordinacion@ong.org"]

    cap = OutboundCapture.objects.filter(canal=channel).latest("id")
    assert cap.modo == OutboundCapture.Modo.CAPTURA
    assert cap.estado == OutboundCapture.Estado.CAPTURADO
    assert cap.payload["subject"] == "Re: Consulta voluntariado"
    assert cap.payload["in_reply_to"] == "<in-201@ejemplo.org>"
    assert "List-Unsubscribe=One-Click" == cap.payload["list_unsubscribe_post"]
    assert "/api/channels/correo/baja/" in cap.payload["list_unsubscribe"]
    assert "Soporte ONG" in cap.payload["body_text"]

    # Segundo envío permitido (límite diario = 2)
    with override_settings(OUTBOUND_MODE="captura"):
        r2 = send_email_outbound(
            channel=channel,
            recipient="carlos@ejemplo.org",
            message_type="text",
            content="Segundo mensaje",
            conversacion_id=ing.conversation_id,
        )
        assert r2.success is True
        # Tercer envío bloqueado por límite diario
        r3 = send_email_outbound(
            channel=channel,
            recipient="carlos@ejemplo.org",
            message_type="text",
            content="Tercer mensaje excede limite",
            conversacion_id=ing.conversation_id,
        )
        assert r3.success is False
        assert "límite diario" in r3.error.lower()


# ---------------------------------------------------------------------------
# 4. Correo: Servidor SMTP + IMAP simulado en modo live y Probar conexión
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_email_live_smtp_and_connection_probe_without_saving_messages(env):
    imap_server = _SimulatedIMAPServer(
        {
            1: _make_raw_email(
                sender="alguien@test.org",
                to="contacto@ong.org",
                subject="No debe guardarse en prueba",
                message_id="<no-save-1@test.org>",
                body_text="Este mensaje no debe guardarse al probar conexion.",
            )
        },
        expected_user="contacto@ong.org",
        expected_pass="secret-live-123",
    )
    smtp_server = _SimulatedSMTPServer()
    t_imap = threading.Thread(target=imap_server.serve_forever, daemon=True)
    t_smtp = threading.Thread(target=smtp_server.serve_forever, daemon=True)
    t_imap.start()
    t_smtp.start()

    try:
        channel = Channel.objects.create(
            organizacion=env["org"],
            nombre="Correo Live Simulado",
            tipo=Channel.TipoCanal.EMAIL,
            external_id="contacto@ong.org",
        )
        account = EmailAccount.objects.create(
            organizacion=env["org"],
            canal=channel,
            proveedor=EmailAccount.Proveedor.IMAP_SMTP,
            direccion_correo="contacto@ong.org",
            imap_host="127.0.0.1",
            imap_port=imap_server.server_address[1],
            imap_use_ssl=False,
            smtp_host="127.0.0.1",
            smtp_port=smtp_server.server_address[1],
            smtp_use_tls=False,
            smtp_use_ssl=False,
            usuario="contacto@ong.org",
        )
        account.password = "secret-live-123"
        account.save()

        # Probar conexión real contra IMAP+SMTP simulados SIN guardar mensajes
        probe = test_email_account_connection(account, probe_network=True)
        assert probe["ok"] is True
        assert probe["datos"]["imap_ok"] is True
        assert probe["datos"]["smtp_ok"] is True
        assert Message.objects.count() == 0

        # Enviar correo en modo live contra servidor SMTP simulado
        with override_settings(OUTBOUND_MODE="live"):
            res = send_email_outbound(
                channel=channel,
                recipient="aliado@institucion.org",
                message_type="text",
                content="Mensaje real a servidor SMTP simulado",
                metadata={"subject": "Propuesta de convenio", "in_reply_to": "<prev-1@institucion.org>"},
                retry_delays=(0.0,),
            )
        assert res.success is True
        assert res.captured is False
        assert len(smtp_server.received_messages) == 1
        raw_sent = smtp_server.received_messages[0]["raw"].decode("utf-8", errors="replace")
        assert "Subject: Propuesta de convenio" in raw_sent
        assert "In-Reply-To: <prev-1@institucion.org>" in raw_sent
        assert "List-Unsubscribe:" in raw_sent
    finally:
        imap_server.shutdown()
        imap_server.server_close()
        smtp_server.shutdown()
        smtp_server.server_close()


# ---------------------------------------------------------------------------
# 5. Correo: Baja de un clic (List-Unsubscribe) y bloqueo de opt-out
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_email_unsubscribe_one_click_and_opt_out_blocks_automated(env):
    anon = _client()
    channel = Channel.objects.create(
        organizacion=env["org"],
        nombre="Correo Boletin",
        tipo=Channel.TipoCanal.EMAIL,
        external_id="boletin@ong.org",
        mensaje_bienvenida="Gracias por escribirnos, te responderemos pronto.",
    )
    account = EmailAccount.objects.create(
        organizacion=env["org"],
        canal=channel,
        proveedor=EmailAccount.Proveedor.IMAP_SMTP,
        direccion_correo="boletin@ong.org",
    )

    # Token inválido rechazado
    bad = anon.post("/api/channels/correo/baja/token.invalido/")
    assert bad.status_code == 400

    # Baja de un clic con token válido
    token = make_unsubscribe_token(env["org"].id, "baja@donante.org", channel.id)
    ok = anon.post(f"/api/channels/correo/baja/{token}/", {"List-Unsubscribe": "One-Click"})
    assert ok.status_code == 200
    assert ok.data["habeas_data_estado"] == Contact.HabeasDataEstado.OPT_OUT

    contact = Contact.objects.get(organizacion=env["org"], correo="baja@donante.org")
    assert contact.habeas_data_estado == Contact.HabeasDataEstado.OPT_OUT
    assert HabeasDataRecord.objects.filter(
        contacto=contact, estado=Contact.HabeasDataEstado.OPT_OUT, fuente="list_unsubscribe"
    ).exists()

    # Envío de campaña o respuesta automática bloqueado para contacto opt-out
    with override_settings(OUTBOUND_MODE="captura"):
        blocked = send_email_outbound(
            channel=channel,
            recipient="baja@donante.org",
            message_type="text",
            content="Campaña mensual",
            metadata={"es_campana": True},
        )
    assert blocked.success is False
    assert "opt-out" in blocked.error.lower()

    # Nuevo correo entrante del contacto opt-out NO dispara mensaje_bienvenida automático
    raw_in = _make_raw_email(
        sender="baja@donante.org",
        to="boletin@ong.org",
        subject="Consulta puntual",
        message_id="<optout-in-1@donante.org>",
        body_text="Tengo una pregunta puntual.",
    )
    ing = ingest_raw_email(account, raw_in)
    assert ing.status == "ingested"
    assert Message.objects.filter(conversacion_id=ing.conversation_id, es_bot=True).count() == 0


# ---------------------------------------------------------------------------
# 6. Correo: OAuth Gmail y Microsoft Graph con state y tokens cifrados
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_email_oauth_gmail_and_graph_encrypted_tokens_and_state_validation(env):
    admin_client = _client(env["admin"])
    res = admin_client.post(
        "/api/channels/correo/cuentas/",
        {
            "nombre_canal": "Gmail Institucional",
            "proveedor": "gmail",
            "direccion_correo": "info@ong.org",
            "oauth_client_id": "gmail-client-id-123",
            "oauth_client_secret": "gmail-secret-xyz-987",
        },
        format="json",
    )
    assert res.status_code == 201
    acc_id = res.data["id"]
    assert "oauth_client_secret" not in res.data
    assert res.data["tiene_oauth_client_secret"] is True

    start_res = admin_client.post(
        f"/api/channels/correo/cuentas/{acc_id}/oauth/iniciar/",
        {"redirect_uri": "https://crm.ong.org/oauth/cb"},
        format="json",
    )
    assert start_res.status_code == 200
    assert "accounts.google.com/o/oauth2/v2/auth" in start_res.data["authorization_url"]
    assert "gmail.modify" in start_res.data["scopes"]
    state = start_res.data["state"]

    # State inválido -> 400
    bad_cb = admin_client.post(
        f"/api/channels/correo/cuentas/{acc_id}/oauth/callback/",
        {"code": "auth-code-1", "state": "wrong-state", "redirect_uri": "https://crm.ong.org/oauth/cb"},
        format="json",
    )
    assert bad_cb.status_code == 400

    # State válido en modo captura -> guarda tokens cifrados
    with override_settings(OUTBOUND_MODE="captura"):
        ok_cb = admin_client.post(
            f"/api/channels/correo/cuentas/{acc_id}/oauth/callback/",
            {"code": "auth-code-1", "state": state, "redirect_uri": "https://crm.ong.org/oauth/cb"},
            format="json",
        )
    assert ok_cb.status_code == 200
    assert ok_cb.data["estado"] == EmailAccount.Estado.CONECTADO

    acc = EmailAccount.objects.get(id=acc_id)
    assert acc._oauth_access_token_enc != ""
    assert acc._oauth_access_token_enc != acc.oauth_access_token
    assert acc.oauth_access_token.startswith("oauth_cap_gmail_")


# ---------------------------------------------------------------------------
# 7. Telegram: Bot API, webhook con secret token, ingesta y salida en captura/live
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_telegram_channel_webhook_secret_token_ingest_and_outbound(env):
    admin_client = _client(env["admin"])
    anon = _client()

    bot_token = "7000111222:AAH-Secret-Telegram-Bot-Token-999"
    secret_token = "tg-webhook-secret-token-2026"

    create_res = admin_client.post(
        "/api/channels/canales/",
        {
            "nombre": "Telegram Atención",
            "tipo": "telegram",
            "nombre_cuenta": "@ong_ayuda_bot",
            "access_token": bot_token,
            "app_secret": secret_token,
        },
        format="json",
    )
    assert create_res.status_code == 201, create_res.data
    ch_id = create_res.data["id"]
    webhook_token = create_res.data["webhook_public_token"]
    assert f"/api/channels/webhooks/telegram/{webhook_token}/" in create_res.data["webhook_url"]
    assert bot_token not in json.dumps(create_res.data)

    # Probar y registrar webhook en modo captura
    with override_settings(OUTBOUND_MODE="captura"):
        test_res = admin_client.post(f"/api/channels/canales/{ch_id}/probar/")
        assert test_res.status_code == 200
        assert test_res.data["ok"] is True

        reg_res = admin_client.post(f"/api/channels/canales/{ch_id}/registrar-webhook/")
        assert reg_res.status_code == 200
        assert reg_res.data["ok"] is True
        assert reg_res.data["captured"] is True

    update_payload = {
        "update_id": 9001001,
        "message": {
            "message_id": 42,
            "from": {"id": 5551234, "is_bot": False, "first_name": "Lucía", "last_name": "Gómez", "username": "luciag"},
            "chat": {"id": 5551234, "type": "private", "first_name": "Lucía"},
            "date": 1765000000,
            "text": "Hola desde Telegram, necesito orientación.",
        },
    }

    # Webhook sin secret token o con token incorrecto -> 403 + log auditoría
    bad_wh = anon.post(
        f"/api/channels/webhooks/telegram/{webhook_token}/",
        data=json.dumps(update_payload),
        content_type="application/json",
        HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="wrong-secret",
    )
    assert bad_wh.status_code == 403
    assert WebhookEventLog.objects.filter(proveedor="telegram", firma_valida=False).exists()
    assert SecurityAuditLog.objects.filter(evento="WEBHOOK_SIGNATURE_INVALID").exists()

    # Webhook con secret token válido -> 200 + crea conversación y mensaje
    good_wh = anon.post(
        f"/api/channels/webhooks/telegram/{webhook_token}/",
        data=json.dumps(update_payload),
        content_type="application/json",
        HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=secret_token,
    )
    assert good_wh.status_code == 200, good_wh.data
    assert good_wh.data["ingested"] == 1

    conv = Conversation.objects.get(canal_id=ch_id, contacto_external_id="5551234")
    assert conv.contacto_nombre == "Lucía Gómez"
    assert Message.objects.filter(conversacion=conv).count() == 1

    # Respuesta saliente en modo captura (token REDACTADO en endpoint_url)
    with override_settings(OUTBOUND_MODE="captura"):
        out_res = admin_client.post(
            f"/api/inbox/conversaciones/{conv.id}/mensajes/",
            {"tipo": "text", "contenido": "¡Hola Lucía! Con gusto te orientamos."},
            format="json",
        )
    assert out_res.status_code == 201
    assert out_res.data["estado_entrega"] == "capturado"

    cap = OutboundCapture.objects.filter(canal_id=ch_id).latest("id")
    assert cap.destinatario == "5551234"
    assert cap.payload["chat_id"] == "5551234"
    assert cap.payload["text"] == "¡Hola Lucía! Con gusto te orientamos."
    assert bot_token not in cap.endpoint_url
    assert "***REDACTED***" in cap.endpoint_url

    # Respuesta saliente en modo live con httpx MockTransport
    channel = Channel.objects.get(id=ch_id)
    captured_requests: list[httpx.Request] = []

    def _mock_handler(req: httpx.Request) -> httpx.Response:
        captured_requests.append(req)
        return httpx.Response(
            200,
            json={"ok": True, "result": {"message_id": 777, "chat": {"id": 5551234}}},
        )

    mock_client = httpx.Client(transport=httpx.MockTransport(_mock_handler))
    try:
        with override_settings(OUTBOUND_MODE="live"):
            live_out = send_outbound_message(
                channel=channel,
                recipient="5551234",
                message_type="text",
                content="Mensaje en vivo Telegram",
                conversacion_id=conv.id,
                http_client=mock_client,
            )
    finally:
        mock_client.close()

    assert live_out.success is True
    assert live_out.captured is False
    assert live_out.external_message_id == "tg_5551234_777"
    assert len(captured_requests) == 1
    assert "/sendMessage" in str(captured_requests[0].url)
