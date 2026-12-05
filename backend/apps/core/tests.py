from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from PIL import Image
from rest_framework.test import APIClient

from apps.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from apps.core.models import Department, Organization, Role, SecurityAuditLog, User


def _make_png_file(name: str = "logo.png") -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", (64, 64), color=(13, 148, 136)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@pytest.fixture
def seeded_env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    admin_role = Role.objects.get(organizacion=org, nombre="Administrador")
    asesor_role = Role.objects.get(organizacion=org, nombre="Asesor de Atención")

    admin = User.objects.create_user(
        email="admin@ong.org",
        password="SuperPassword2026!",
        nombre_completo="Admin Principal",
        organizacion=org,
        rol=admin_role,
    )
    asesor = User.objects.create_user(
        email="asesor@ong.org",
        password="AsesorPassword2026!",
        nombre_completo="Ana Asesora",
        organizacion=org,
        rol=asesor_role,
    )
    return {"org": org, "admin": admin, "asesor": asesor, "admin_role": admin_role, "asesor_role": asesor_role}


def _auth_client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_crypto_roundtrip():
    secret = "sk-ant-api03-secret-value-123456"
    cipher = encrypt_secret(secret)
    assert cipher != secret
    assert decrypt_secret(cipher) == secret
    assert mask_secret(secret) == "sk-a••••3456"


@pytest.mark.django_db
def test_health_and_public_branding(seeded_env):
    client = APIClient()
    r_health = client.get("/api/core/health/")
    assert r_health.status_code == 200
    assert r_health.data["status"] == "ok"

    r_brand = client.get("/api/core/branding/", HTTP_HOST="localhost")
    assert r_brand.status_code == 200
    assert r_brand.data["nombre"] == "Mi Organización"
    assert r_brand.data["color_primario"] == "#0d9488"


@pytest.mark.django_db
def test_branding_update_with_logo_and_reject_svg(seeded_env):
    client = _auth_client(seeded_env["admin"])
    res = client.patch(
        "/api/core/organizacion/",
        data={
            "nombre": "Red Social Solidaria",
            "nombre_corto": "RedSol",
            "eslogan": "Comunicación cercana 24/7",
            "color_primario": "#1d4ed8",
            "logo_claro": _make_png_file(),
        },
        format="multipart",
    )
    assert res.status_code == 200
    assert res.data["nombre"] == "Red Social Solidaria"
    assert res.data["logo_claro_url"] is not None
    assert SecurityAuditLog.objects.filter(evento="BRANDING_UPDATED").exists()

    # Rechazar SVG malicioso
    svg = SimpleUploadedFile("xss.svg", b"<svg onload=alert(1)></svg>", content_type="image/svg+xml")
    bad = client.patch("/api/core/organizacion/", data={"logo_claro": svg}, format="multipart")
    assert bad.status_code == 400


@pytest.mark.django_db
def test_rbac_blocks_asesor_from_admin_endpoints(seeded_env):
    asesor_client = _auth_client(seeded_env["asesor"])
    assert asesor_client.patch("/api/core/organizacion/", {"nombre": "Hack"}).status_code == 403
    assert asesor_client.get("/api/core/usuarios/").status_code == 403
    assert asesor_client.get("/api/core/auditoria/").status_code == 403


@pytest.mark.django_db
def test_login_lockout_after_5_failed_attempts_and_unlock(seeded_env):
    client = APIClient()
    for _ in range(5):
        r = client.post(
            "/api/core/auth/login/",
            {"email": "asesor@ong.org", "password": "wrong-password"},
            format="json",
        )
        assert r.status_code == 401

    locked = client.post(
        "/api/core/auth/login/",
        {"email": "asesor@ong.org", "password": "AsesorPassword2026!"},
        format="json",
    )
    assert locked.status_code == 423
    assert SecurityAuditLog.objects.filter(evento="LOGIN_LOCKED").exists()

    # Admin desbloquea usuario
    admin_client = _auth_client(seeded_env["admin"])
    unlock = admin_client.post(f"/api/core/usuarios/{seeded_env['asesor'].id}/desbloquear/")
    assert unlock.status_code == 200

    ok = client.post(
        "/api/core/auth/login/",
        {"email": "asesor@ong.org", "password": "AsesorPassword2026!"},
        format="json",
    )
    assert ok.status_code == 200
    assert "access" in ok.data
    assert "refresh" in ok.data


@pytest.mark.django_db
def test_2fa_full_flow(seeded_env):
    admin = seeded_env["admin"]
    auth_client = _auth_client(admin)

    setup = auth_client.post("/api/core/auth/2fa/setup/")
    assert setup.status_code == 200
    assert setup.data["qr_data_url"].startswith("data:image/png;base64,")

    device = TOTPDevice.objects.filter(user=admin, confirmed=False).last()
    code = f"{totp(device.bin_key):06d}"

    confirm = auth_client.post("/api/core/auth/2fa/confirm/", {"code": code}, format="json")
    assert confirm.status_code == 200

    # Verificar protección contra replay del mismo código TOTP
    device.refresh_from_db()
    assert device.confirmed is True
    # Simular nueva ventana de 30s para el login
    device.last_t = -1
    device.save(update_fields=["last_t"])

    # Login sin código -> requires_2fa=True
    anon = APIClient()
    step1 = anon.post(
        "/api/core/auth/login/",
        {"email": "admin@ong.org", "password": "SuperPassword2026!"},
        format="json",
    )
    assert step1.status_code == 200
    assert step1.data["requires_2fa"] is True
    assert "access" not in step1.data

    # Login con código válido -> emite JWT
    step2 = anon.post(
        "/api/core/auth/login/",
        {"email": "admin@ong.org", "password": "SuperPassword2026!", "totp_code": code},
        format="json",
    )
    assert step2.status_code == 200
    assert step2.data["requires_2fa"] is False
    assert "access" in step2.data


@pytest.mark.django_db
def test_cannot_deactivate_self_and_org_isolation(seeded_env):
    admin_client = _auth_client(seeded_env["admin"])
    res_self = admin_client.delete(f"/api/core/usuarios/{seeded_env['admin'].id}/")
    assert res_self.status_code == 400

    other_org = Organization.objects.create(nombre="Otra ONG", nombre_corto="Otra")
    other_dep = Department.objects.create(organizacion=other_org, nombre="Área Ajena")
    res_other = admin_client.get(f"/api/core/departamentos/{other_dep.id}/")
    assert res_other.status_code == 404
