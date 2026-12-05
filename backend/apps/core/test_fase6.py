"""Fase 6: webhooks entre organizaciones, contraseña temporal, 2FA de plataforma y seeds por organización."""

import json

import pytest
from django.core.management import call_command
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APIClient

from apps.channels.meta import compute_meta_hmac_signature
from apps.channels.models import Channel
from apps.contacts.models import Contact
from apps.core.models import Organization, Role, User
from apps.core.platform_services import crear_organizacion
from apps.inbox.models import Conversation, Message

PASSWORD = "Password2026!A"


@pytest.fixture
def orgs(db):
    call_command("seed_permisos")
    org_a = Organization.objects.get(slug="mi-organizacion")
    org_b = Organization.objects.create(nombre="Organización B", slug="org-b")
    return org_a, org_b


def _login(email, password=PASSWORD, **extra):
    return APIClient().post("/api/core/auth/login/", {"email": email, "password": password, **extra}, format="json")


# --- webhooks: un token de A nunca escribe en B ---


def _payload_meta(phone_id, texto):
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "waba", "changes": [{"field": "messages", "value": {
            "metadata": {"phone_number_id": phone_id},
            "contacts": [{"wa_id": "50370000001", "profile": {"name": "Visitante"}}],
            "messages": [{"id": "wamid.X1", "from": "50370000001", "timestamp": "1733350000",
                          "type": "text", "text": {"body": texto}}],
        }}]}],
    }


@pytest.mark.django_db
def test_webhook_meta_con_token_de_a_no_crea_mensajes_en_b(orgs):
    org_a, org_b = orgs
    ch_a = Channel(organizacion=org_a, nombre="WA A", tipo=Channel.TipoCanal.WHATSAPP_CLOUD, external_id="phone_a")
    ch_a.app_secret = "sec-a"
    ch_a.save()
    ch_b = Channel(organizacion=org_b, nombre="WA B", tipo=Channel.TipoCanal.WHATSAPP_CLOUD, external_id="phone_b")
    ch_b.app_secret = "sec-b"
    ch_b.save()

    # Token y firma de A, pero el payload apunta al número de B.
    raw = json.dumps(_payload_meta("phone_b", "Intento de cruce")).encode()
    r = APIClient().post(
        f"/api/channels/webhooks/meta/{ch_a.webhook_public_token}/",
        data=raw,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(raw, "sec-a"),
    )
    assert r.status_code in (200, 400, 404)
    assert not Message.objects.unscoped().filter(conversacion__organizacion=org_b).exists()
    assert not Conversation.objects.unscoped().filter(organizacion=org_b).exists()
    assert not Contact.objects.unscoped().filter(organizacion=org_b).exists()
    # La firma de A tampoco vale contra el token de B.
    r2 = APIClient().post(
        f"/api/channels/webhooks/meta/{ch_b.webhook_public_token}/",
        data=raw,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(raw, "sec-a"),
    )
    assert r2.status_code == 403
    assert not Message.objects.unscoped().filter(conversacion__organizacion=org_b).exists()


@pytest.mark.django_db
def test_webhook_webchat_cada_token_escribe_solo_en_su_organizacion(orgs):
    org_a, org_b = orgs
    ch_a = Channel.objects.create(organizacion=org_a, nombre="Web A", tipo=Channel.TipoCanal.WEBCHAT)
    ch_b = Channel.objects.create(organizacion=org_b, nombre="Web B", tipo=Channel.TipoCanal.WEBCHAT)
    anon = APIClient()
    r = anon.post(
        f"/api/channels/webhooks/webchat/{ch_a.webhook_public_token}/mensaje/",
        {"session_id": "sess_1", "nombre": "V", "contenido": "Hola A"},
        format="json",
    )
    assert r.status_code == 201
    assert Message.objects.unscoped().filter(conversacion__organizacion=org_a).count() == 1
    assert not Message.objects.unscoped().filter(conversacion__organizacion=org_b).exists()
    # La misma sesión leída con el token de B no ve la conversación de A.
    g = anon.get(f"/api/channels/webhooks/webchat/{ch_b.webhook_public_token}/mensajes/", {"session_id": "sess_1"})
    assert g.status_code == 200 and g.data["mensajes"] == []


# --- contraseña temporal ---


@pytest.fixture
def org_nueva(db):
    call_command("seed_permisos")
    org, admin, temporal = crear_organizacion(
        nombre="Fundación Sol", slug="sol", dominio="sol.test",
        admin_email="admin@sol.test", admin_nombre="Ana Sol",
    )
    return org, admin, temporal


@pytest.mark.django_db
def test_admin_creado_en_el_alta_debe_cambiar_la_contrasena(org_nueva):
    _, admin, temporal = org_nueva
    assert admin.debe_cambiar_password is True
    r = _login("admin@sol.test", temporal)
    assert r.status_code == 200
    assert r.data["user"]["debe_cambiar_password"] is True

    cli = APIClient()
    cli.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    # Bloqueado en todo salvo me / cambio de contraseña / logout
    bloqueo = cli.get("/api/core/usuarios/")
    assert bloqueo.status_code == 403
    assert "contraseña temporal" in str(bloqueo.data)
    assert cli.get("/api/core/auth/me/").status_code == 200

    nueva = "Nueva-Segura-2026!"
    assert cli.post("/api/core/auth/change-password/", {"password_actual": temporal, "password_nuevo": nueva},
                    format="json").status_code == 200
    admin.refresh_from_db()
    assert admin.debe_cambiar_password is False
    r2 = _login("admin@sol.test", nueva)
    assert r2.data["user"]["debe_cambiar_password"] is False
    cli.credentials(HTTP_AUTHORIZATION=f"Bearer {r2.data['access']}")
    assert cli.get("/api/core/usuarios/").status_code == 200


@pytest.mark.django_db
def test_el_usuario_no_puede_apagar_la_bandera_por_la_api(org_nueva):
    _, admin, temporal = org_nueva
    cli = APIClient()
    cli.credentials(HTTP_AUTHORIZATION=f"Bearer {_login('admin@sol.test', temporal).data['access']}")
    cli.patch("/api/core/auth/me/", {"debe_cambiar_password": False}, format="json")
    admin.refresh_from_db()
    assert admin.debe_cambiar_password is True


@pytest.mark.django_db
def test_usuarios_normales_no_tienen_la_bandera(orgs):
    org_a, _ = orgs
    u = User.objects.create_user(email="u@a.test", password=PASSWORD, organizacion=org_a,
                                 rol=Role.objects.get(organizacion=org_a, nombre="Administrador"))
    assert u.debe_cambiar_password is False


# --- 2FA del administrador de plataforma ---


def _codigo(device):
    return str(totp(device.bin_key, device.step, device.t0, device.digits, device.drift)).zfill(device.digits)


@pytest.mark.django_db
def test_login_de_admin_de_plataforma_exige_segundo_factor(db):
    plat = User.objects.create_superuser(email="plat@x.test", password="Platform2026!X", organizacion=None)
    dev = TOTPDevice.objects.create(user=plat, name="t", confirmed=True)

    sin_codigo = _login("plat@x.test", "Platform2026!X")
    assert sin_codigo.status_code == 200 and sin_codigo.data == {"requires_2fa": True}
    assert "access" not in sin_codigo.data

    malo = _login("plat@x.test", "Platform2026!X", totp_code="000000" if _codigo(dev) != "000000" else "111111")
    assert malo.status_code == 401 and "access" not in malo.data

    dev.refresh_from_db()
    assert dev.throttling_failure_count == 1  # django-otp frena la fuerza bruta del código
    dev.throttle_reset()
    bueno = _login("plat@x.test", "Platform2026!X", totp_code=_codigo(dev))
    assert bueno.status_code == 200 and bueno.data["access"]
    cli = APIClient()
    cli.credentials(HTTP_AUTHORIZATION=f"Bearer {bueno.data['access']}")
    assert cli.get("/api/plataforma/organizaciones/").status_code == 200


@pytest.mark.django_db
def test_admin_de_plataforma_sin_totp_entra_pero_no_opera(db):
    User.objects.create_superuser(email="plat@x.test", password="Platform2026!X", organizacion=None)
    r = _login("plat@x.test", "Platform2026!X")
    assert r.status_code == 200
    cli = APIClient()
    cli.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    assert cli.get("/api/plataforma/organizaciones/").status_code == 403
    assert cli.post("/api/core/auth/2fa/setup/").status_code == 200  # puede activar su 2FA


# --- seeds por organización ---


@pytest.mark.django_db
def test_seed_admin_y_seed_demo_aceptan_organizacion(orgs):
    org_a, org_b = orgs
    call_command("seed_permisos")
    from apps.core.org_bootstrap import sembrar_roles

    sembrar_roles(org_b)
    call_command("seed_admin", "--organizacion", "org-b", "--email", "root@b.test", "--password", "Clave-Larga-2026!")
    assert User.objects.get(email="root@b.test").organizacion_id == org_b.id
    call_command("seed_demo", "--organizacion", "org-b")
    assert Contact.objects.unscoped().filter(organizacion=org_b).exists()
    assert not Contact.objects.unscoped().filter(organizacion=org_a).exists()
    demo = User.objects.filter(email__startswith="demo.")
    assert demo.exists() and all(u.organizacion_id == org_b.id for u in demo)
    # --reset solo toca la organización indicada
    call_command("seed_demo", "--organizacion", str(org_b.id), "--reset")
    assert not Contact.objects.unscoped().filter(organizacion=org_b).exists()


@pytest.mark.django_db
def test_seed_demo_organizacion_inexistente(orgs):
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("seed_demo", "--organizacion", "no-existe")
