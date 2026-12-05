"""Pruebas de autenticación OAuth 2.0 / OIDC con Google (login, 2FA, vinculación y seguridad)."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.management import call_command
from django.utils import timezone
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.core import google_auth
from apps.core.models import Organization, Role, SecurityAuditLog, User

TEST_CLIENT_ID = "test-google-client-id.apps.googleusercontent.com"
TEST_CLIENT_SECRET = "test-google-client-secret"
TEST_REDIRECT_URI = "http://localhost:3000/login/google/callback"


class _FakeHTTPResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self._payload


@pytest.fixture
def rsa_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = "google-test-kid-1"
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"
    return {"private_key": private_key, "jwk": public_jwk}


@pytest.fixture
def google_env(db, settings, rsa_keypair):
    settings.GOOGLE_OAUTH_CLIENT_ID = TEST_CLIENT_ID
    settings.GOOGLE_OAUTH_CLIENT_SECRET = TEST_CLIENT_SECRET
    settings.GOOGLE_OAUTH_REDIRECT_URI = ""
    settings.CORS_ALLOWED_ORIGINS = ["http://localhost:3000", "https://crm.sol.org"]
    settings.DEBUG = True

    call_command("seed_permisos")
    org = Organization.objects.first()
    admin_role = Role.objects.get(organizacion=org, nombre="Administrador")
    asesor_role = Role.objects.get(organizacion=org, nombre="Asesor de Atención")

    admin = User.objects.create_user(
        email="admin@sol.org",
        password="AdminPassword2026!",
        nombre_completo="Admin Sol",
        organizacion=org,
        rol=admin_role,
    )
    asesor = User.objects.create_user(
        email="asesor@sol.org",
        password="AsesorPassword2026!",
        nombre_completo="Ana Asesora",
        organizacion=org,
        rol=asesor_role,
    )
    platform = User.objects.create_superuser(
        email="plataforma@cible.org",
        password="PlatformPassword2026!",
        nombre_completo="Admin Plataforma",
        organizacion=None,
    )
    return {
        "org": org,
        "admin": admin,
        "asesor": asesor,
        "platform": platform,
        "rsa": rsa_keypair,
    }


def _sign_id_token(
    rsa_keypair: dict,
    *,
    sub: str,
    email: str,
    nonce: str,
    email_verified: bool = True,
    aud: str = TEST_CLIENT_ID,
    iss: str = "https://accounts.google.com",
    exp_offset_seconds: int = 300,
) -> str:
    now_ts = int(timezone.now().timestamp())
    payload = {
        "iss": iss,
        "aud": aud,
        "sub": sub,
        "email": email,
        "email_verified": email_verified,
        "name": "Usuario Google",
        "nonce": nonce,
        "iat": now_ts,
        "exp": now_ts + exp_offset_seconds,
    }
    return jwt.encode(
        payload,
        rsa_keypair["private_key"],
        algorithm="RS256",
        headers={"kid": rsa_keypair["jwk"]["kid"]},
    )


def _mock_google_exchange(monkeypatch, rsa_keypair: dict, id_token: str, *, expected_challenge: str | None = None):
    captured: dict = {}

    def fake_get(url: str, timeout: float = 10.0):
        assert url == google_auth.GOOGLE_JWKS_URL
        return _FakeHTTPResponse(200, {"keys": [rsa_keypair["jwk"]]})

    def fake_post(url: str, data: dict, timeout: float = 10.0):
        assert url == google_auth.GOOGLE_TOKEN_URL
        captured["token_request"] = data
        if expected_challenge is not None:
            verifier = data["code_verifier"]
            computed = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
            assert computed == expected_challenge
        return _FakeHTTPResponse(200, {"access_token": "ya29.fake", "id_token": id_token})

    monkeypatch.setattr(google_auth.httpx, "get", fake_get)
    monkeypatch.setattr(google_auth.httpx, "post", fake_post)
    return captured


def _start_google_flow(client: APIClient, endpoint: str = "/api/core/auth/google/start/", redirect_uri: str = TEST_REDIRECT_URI):
    res = client.post(endpoint, {"redirect_uri": redirect_uri}, format="json")
    assert res.status_code == 200
    parsed = urlparse(res.data["authorization_url"])
    params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    return res, params


@pytest.mark.django_db
def test_providers_reflects_configuration(settings):
    client = APIClient()
    settings.GOOGLE_OAUTH_CLIENT_ID = ""
    settings.GOOGLE_OAUTH_CLIENT_SECRET = ""
    r_off = client.get("/api/core/auth/providers/")
    assert r_off.status_code == 200
    assert r_off.data == {"google_enabled": False}

    settings.GOOGLE_OAUTH_CLIENT_ID = TEST_CLIENT_ID
    settings.GOOGLE_OAUTH_CLIENT_SECRET = TEST_CLIENT_SECRET
    r_on = client.get("/api/core/auth/providers/")
    assert r_on.status_code == 200
    assert r_on.data == {"google_enabled": True}


@pytest.mark.django_db
def test_google_start_rejects_unconfigured_and_untrusted_redirect(google_env, settings):
    client = APIClient()

    # Origen no autorizado -> 400
    bad_origin = client.post(
        "/api/core/auth/google/start/",
        {"redirect_uri": "https://evil.example.com/login/google/callback"},
        format="json",
    )
    assert bad_origin.status_code == 400

    # Ruta distinta al callback -> 400
    bad_path = client.post(
        "/api/core/auth/google/start/",
        {"redirect_uri": "http://localhost:3000/otra-ruta"},
        format="json",
    )
    assert bad_path.status_code == 400

    # Deshabilitado -> 503
    settings.GOOGLE_OAUTH_CLIENT_ID = ""
    disabled = client.post(
        "/api/core/auth/google/start/",
        {"redirect_uri": TEST_REDIRECT_URI},
        format="json",
    )
    assert disabled.status_code == 503


@pytest.mark.django_db
def test_google_login_existing_user_auto_links_and_emits_jwt_with_org_id(google_env, monkeypatch):
    client = APIClient()
    _, params = _start_google_flow(client)
    assert params["code_challenge_method"] == "S256"
    assert params["client_id"] == TEST_CLIENT_ID

    id_token = _sign_id_token(
        google_env["rsa"],
        sub="google-sub-asesor-1",
        email="asesor@sol.org",
        nonce=params["nonce"],
    )
    _mock_google_exchange(
        monkeypatch,
        google_env["rsa"],
        id_token,
        expected_challenge=params["code_challenge"],
    )

    res = client.post(
        "/api/core/auth/google/callback/",
        {"code": "auth-code-123", "state": params["state"]},
        format="json",
    )
    assert res.status_code == 200
    assert res.data["requires_2fa"] is False
    assert AccessToken(res.data["access"])["org_id"] == google_env["org"].id
    assert res.data["user"]["google_vinculado"] is True
    assert res.data["user"]["google_email"] == "asesor@sol.org"

    asesor = User.objects.get(pk=google_env["asesor"].pk)
    assert asesor.google_sub == "google-sub-asesor-1"
    assert asesor.google_vinculado_en is not None
    assert SecurityAuditLog.objects.filter(evento="LOGIN_GOOGLE_OK", usuario=asesor, exito=True).exists()

    # El mismo state no puede reutilizarse (anti-replay)
    replay = client.post(
        "/api/core/auth/google/callback/",
        {"code": "auth-code-123", "state": params["state"]},
        format="json",
    )
    assert replay.status_code == 400


@pytest.mark.django_db
def test_google_login_rejects_unregistered_unverified_locked_and_suspended_org(google_env, monkeypatch):
    client = APIClient()

    # 1. Usuario no registrado -> 403
    _, params = _start_google_flow(client)
    id_token = _sign_id_token(
        google_env["rsa"], sub="sub-unknown", email="intruso@gmail.com", nonce=params["nonce"]
    )
    _mock_google_exchange(monkeypatch, google_env["rsa"], id_token)
    r_unknown = client.post(
        "/api/core/auth/google/callback/",
        {"code": "c1", "state": params["state"]},
        format="json",
    )
    assert r_unknown.status_code == 403
    assert SecurityAuditLog.objects.filter(
        evento="LOGIN_GOOGLE_FAIL", email_referencia="intruso@gmail.com", exito=False
    ).exists()

    # 2. Correo no verificado en Google -> 403
    _, params = _start_google_flow(client)
    id_token = _sign_id_token(
        google_env["rsa"],
        sub="sub-unverified",
        email="asesor@sol.org",
        nonce=params["nonce"],
        email_verified=False,
    )
    _mock_google_exchange(monkeypatch, google_env["rsa"], id_token)
    r_unverified = client.post(
        "/api/core/auth/google/callback/",
        {"code": "c2", "state": params["state"]},
        format="json",
    )
    assert r_unverified.status_code == 403

    # 3. Usuario bloqueado -> 423
    asesor = google_env["asesor"]
    asesor.bloqueado_hasta = timezone.now() + timedelta(minutes=10)
    asesor.save(update_fields=["bloqueado_hasta"])
    _, params = _start_google_flow(client)
    id_token = _sign_id_token(
        google_env["rsa"], sub="sub-locked", email="asesor@sol.org", nonce=params["nonce"]
    )
    _mock_google_exchange(monkeypatch, google_env["rsa"], id_token)
    r_locked = client.post(
        "/api/core/auth/google/callback/",
        {"code": "c3", "state": params["state"]},
        format="json",
    )
    assert r_locked.status_code == 423
    asesor.bloqueado_hasta = None
    asesor.save(update_fields=["bloqueado_hasta"])

    # 4. Organización suspendida -> 403
    org = google_env["org"]
    org.estado = Organization.Estado.SUSPENDIDA
    org.save(update_fields=["estado"])
    _, params = _start_google_flow(client)
    id_token = _sign_id_token(
        google_env["rsa"], sub="sub-susp", email="asesor@sol.org", nonce=params["nonce"]
    )
    _mock_google_exchange(monkeypatch, google_env["rsa"], id_token)
    r_susp = client.post(
        "/api/core/auth/google/callback/",
        {"code": "c4", "state": params["state"]},
        format="json",
    )
    assert r_susp.status_code == 403
    assert SecurityAuditLog.objects.filter(evento="LOGIN_GOOGLE_ORG_SUSPENDED", exito=False).exists()


@pytest.mark.django_db
def test_google_login_rejects_nonce_mismatch_and_different_linked_sub(google_env, monkeypatch):
    client = APIClient()

    # Nonce distinto -> 401
    _, params = _start_google_flow(client)
    bad_nonce_token = _sign_id_token(
        google_env["rsa"], sub="sub-1", email="asesor@sol.org", nonce="otro-nonce"
    )
    _mock_google_exchange(monkeypatch, google_env["rsa"], bad_nonce_token)
    r_nonce = client.post(
        "/api/core/auth/google/callback/",
        {"code": "c1", "state": params["state"]},
        format="json",
    )
    assert r_nonce.status_code == 401

    # Usuario ya vinculado a otro google_sub -> 403
    asesor = google_env["asesor"]
    asesor.google_sub = "sub-original"
    asesor.google_email = "asesor@sol.org"
    asesor.save(update_fields=["google_sub", "google_email"])

    _, params = _start_google_flow(client)
    other_sub_token = _sign_id_token(
        google_env["rsa"], sub="sub-otro", email="asesor@sol.org", nonce=params["nonce"]
    )
    _mock_google_exchange(monkeypatch, google_env["rsa"], other_sub_token)
    r_sub = client.post(
        "/api/core/auth/google/callback/",
        {"code": "c2", "state": params["state"]},
        format="json",
    )
    assert r_sub.status_code == 403


@pytest.mark.django_db
def test_google_login_with_2fa_requires_totp_and_burns_challenge_after_failures(google_env, monkeypatch):
    platform = google_env["platform"]
    device = TOTPDevice.objects.create(user=platform, name="Authenticator", confirmed=True)
    client = APIClient()

    _, params = _start_google_flow(client)
    id_token = _sign_id_token(
        google_env["rsa"],
        sub="sub-platform-1",
        email="plataforma@cible.org",
        nonce=params["nonce"],
    )
    _mock_google_exchange(monkeypatch, google_env["rsa"], id_token)

    step1 = client.post(
        "/api/core/auth/google/callback/",
        {"code": "c-2fa", "state": params["state"]},
        format="json",
    )
    assert step1.status_code == 200
    assert step1.data["requires_2fa"] is True
    assert "access" not in step1.data
    challenge_token = step1.data["challenge_token"]
    assert challenge_token

    # No vincula todavía antes de superar 2FA
    platform.refresh_from_db()
    assert platform.google_sub is None

    # Código inválido -> 401
    bad = client.post(
        "/api/core/auth/google/verify-2fa/",
        {"challenge_token": challenge_token, "totp_code": "000000"},
        format="json",
    )
    assert bad.status_code == 401
    assert SecurityAuditLog.objects.filter(evento="LOGIN_GOOGLE_2FA_FAIL", usuario=platform).exists()

    # Limpiar cooldown interno de 1s de django_otp tras el fallo anterior
    device.refresh_from_db()
    device.throttling_failure_count = 0
    device.throttling_failure_timestamp = None
    device.save(update_fields=["throttling_failure_count", "throttling_failure_timestamp"])

    # Código válido -> emite JWT (org_id=None para admin de plataforma) y vincula google_sub
    valid_code = f"{totp(device.bin_key):06d}"
    ok = client.post(
        "/api/core/auth/google/verify-2fa/",
        {"challenge_token": challenge_token, "totp_code": valid_code},
        format="json",
    )
    assert ok.status_code == 200
    assert ok.data["requires_2fa"] is False
    assert AccessToken(ok.data["access"])["org_id"] is None
    platform.refresh_from_db()
    assert platform.google_sub == "sub-platform-1"
    assert SecurityAuditLog.objects.filter(evento="LOGIN_GOOGLE_OK", usuario=platform).exists()

    # El reto ya fue consumido -> 401
    reused = client.post(
        "/api/core/auth/google/verify-2fa/",
        {"challenge_token": challenge_token, "totp_code": valid_code},
        format="json",
    )
    assert reused.status_code == 401

    # 5 fallos agotan y destruyen el reto de 2FA
    challenge2 = google_auth.create_2fa_challenge(
        user_id=platform.id,
        google_sub="sub-platform-1",
        google_email="plataforma@cible.org",
        should_link=False,
    )
    for _ in range(google_auth.CHALLENGE_2FA_MAX_ATTEMPTS):
        r = client.post(
            "/api/core/auth/google/verify-2fa/",
            {"challenge_token": challenge2, "totp_code": "999999"},
            format="json",
        )
        assert r.status_code == 401
    assert google_auth.get_2fa_challenge(challenge2) is None


@pytest.mark.django_db
def test_google_link_confirm_conflict_and_unlink(google_env, monkeypatch):
    admin = google_env["admin"]
    asesor = google_env["asesor"]

    admin_client = APIClient()
    admin_client.force_authenticate(user=admin)

    # Vincular correo Google diferente al de Cible (válido si el usuario lo autoriza autenticado)
    _, params = _start_google_flow(admin_client, endpoint="/api/core/auth/google/link/start/")
    id_token = _sign_id_token(
        google_env["rsa"],
        sub="sub-admin-personal",
        email="admin.personal@gmail.com",
        nonce=params["nonce"],
    )
    _mock_google_exchange(monkeypatch, google_env["rsa"], id_token)

    linked = admin_client.post(
        "/api/core/auth/google/link/confirm/",
        {"code": "link-1", "state": params["state"]},
        format="json",
    )
    assert linked.status_code == 200
    assert linked.data["google_vinculado"] is True
    assert linked.data["google_email"] == "admin.personal@gmail.com"
    assert SecurityAuditLog.objects.filter(evento="GOOGLE_LINKED", usuario=admin).exists()

    # Otro usuario intenta vincular la misma cuenta Google -> 409
    asesor_client = APIClient()
    asesor_client.force_authenticate(user=asesor)
    _, params2 = _start_google_flow(asesor_client, endpoint="/api/core/auth/google/link/start/")
    id_token2 = _sign_id_token(
        google_env["rsa"],
        sub="sub-admin-personal",
        email="admin.personal@gmail.com",
        nonce=params2["nonce"],
    )
    _mock_google_exchange(monkeypatch, google_env["rsa"], id_token2)
    conflict = asesor_client.post(
        "/api/core/auth/google/link/confirm/",
        {"code": "link-2", "state": params2["state"]},
        format="json",
    )
    assert conflict.status_code == 409

    # Usuario autenticado no puede usar el state de otro usuario -> 403
    _, params3 = _start_google_flow(admin_client, endpoint="/api/core/auth/google/link/start/")
    cross_user = asesor_client.post(
        "/api/core/auth/google/link/confirm/",
        {"code": "link-3", "state": params3["state"]},
        format="json",
    )
    assert cross_user.status_code == 403

    # Sin contraseña utilizable no puede desvincular -> 400
    admin.set_unusable_password()
    admin.save(update_fields=["password"])
    blocked_unlink = admin_client.post("/api/core/auth/google/unlink/")
    assert blocked_unlink.status_code == 400

    # Con contraseña activa sí puede desvincular -> 200
    admin.set_password("NewPassword2026!")
    admin.save(update_fields=["password"])
    unlinked = admin_client.post("/api/core/auth/google/unlink/")
    assert unlinked.status_code == 200
    assert unlinked.data["google_vinculado"] is False
    assert unlinked.data["google_email"] == ""
    assert SecurityAuditLog.objects.filter(evento="GOOGLE_UNLINKED", usuario=admin).exists()
