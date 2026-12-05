"""Servicio de autenticación OAuth 2.0 / OIDC con Google (Authorization Code + PKCE + state + nonce)."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode, urlparse

import httpx
import jwt
from django.conf import settings
from django.core.cache import cache

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
GOOGLE_SCOPES = "openid email profile"
GOOGLE_CALLBACK_PATH = "/login/google/callback"

OAUTH_STATE_CACHE_PREFIX = "cible:google_oauth_state:"
OAUTH_STATE_TTL_SECONDS = 600  # 10 minutos
JWKS_CACHE_KEY = "cible:google_oauth_jwks"
JWKS_CACHE_TTL_SECONDS = 3600  # 1 hora
CHALLENGE_2FA_CACHE_PREFIX = "cible:google_2fa_challenge:"
CHALLENGE_2FA_TTL_SECONDS = 300  # 5 minutos
CHALLENGE_2FA_MAX_ATTEMPTS = 5


class GoogleAuthError(Exception):
    """Error controlado en el flujo OAuth 2.0 / OIDC con Google."""

    def __init__(self, message: str, *, status_code: int = 400, reason: str = "google_auth_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.reason = reason


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    email_verified: bool
    name: str = ""
    picture: str = ""


def is_google_oauth_enabled() -> bool:
    return bool(
        getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
        and getattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", "")
    )


def _origin_of(url: str) -> str:
    parsed = urlparse(url.strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def validate_redirect_uri(redirect_uri: str | None) -> str:
    """Valida el redirect_uri contra GOOGLE_OAUTH_REDIRECT_URI o CORS_ALLOWED_ORIGINS + ruta de callback."""
    configured = getattr(settings, "GOOGLE_OAUTH_REDIRECT_URI", "").strip()
    candidate = (redirect_uri or "").strip()

    if not candidate:
        if configured:
            return configured
        raise GoogleAuthError(
            "Falta la URL de retorno (redirect_uri) para iniciar sesión con Google.",
            status_code=400,
            reason="redirect_uri_missing",
        )

    if configured and candidate == configured:
        return configured

    parsed = urlparse(candidate)
    allowed_schemes = ("https", "http") if settings.DEBUG else ("https",)
    if parsed.scheme.lower() not in allowed_schemes or not parsed.netloc:
        raise GoogleAuthError(
            "La URL de retorno de Google no es válida.",
            status_code=400,
            reason="redirect_uri_invalid",
        )
    if parsed.query or parsed.fragment or parsed.path.rstrip("/") != GOOGLE_CALLBACK_PATH:
        raise GoogleAuthError(
            "La ruta de retorno de Google no está permitida.",
            status_code=400,
            reason="redirect_uri_path_invalid",
        )

    allowed_origins = {_origin_of(o) for o in getattr(settings, "CORS_ALLOWED_ORIGINS", [])}
    allowed_origins.discard("")
    if _origin_of(candidate) not in allowed_origins:
        raise GoogleAuthError(
            "El origen de retorno de Google no está autorizado en esta instancia.",
            status_code=400,
            reason="redirect_uri_origin_not_allowed",
        )
    return candidate


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def create_oauth_authorization(
    *,
    purpose: str,
    redirect_uri: str | None,
    user_id: int | None = None,
) -> tuple[str, str]:
    """Crea estado PKCE/nonce en caché y devuelve `(authorization_url, state)`."""
    if not is_google_oauth_enabled():
        raise GoogleAuthError(
            "La autenticación con Google no está configurada en esta instancia.",
            status_code=503,
            reason="google_not_configured",
        )

    validated_redirect = validate_redirect_uri(redirect_uri)
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(64)

    cache.set(
        f"{OAUTH_STATE_CACHE_PREFIX}{state}",
        {
            "purpose": purpose,
            "redirect_uri": validated_redirect,
            "user_id": user_id,
            "nonce": nonce,
            "code_verifier": code_verifier,
        },
        timeout=OAUTH_STATE_TTL_SECONDS,
    )

    params = {
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "redirect_uri": validated_redirect,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "state": state,
        "nonce": nonce,
        "code_challenge": _pkce_challenge(code_verifier),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}", state


def consume_oauth_state(state: str, *, expected_purpose: str) -> dict:
    """Consume un state OAuth de un solo uso y valida su propósito."""
    clean_state = (state or "").strip()
    if not clean_state:
        raise GoogleAuthError(
            "Falta el parámetro de seguridad de Google. Intenta iniciar sesión nuevamente.",
            status_code=400,
            reason="state_missing",
        )
    cache_key = f"{OAUTH_STATE_CACHE_PREFIX}{clean_state}"
    payload = cache.get(cache_key)
    cache.delete(cache_key)
    if not isinstance(payload, dict) or payload.get("purpose") != expected_purpose:
        raise GoogleAuthError(
            "La solicitud de inicio de sesión con Google expiró o no es válida. Intenta nuevamente.",
            status_code=400,
            reason="state_invalid",
        )
    return payload


def _fetch_google_jwks(*, force_refresh: bool = False) -> list[dict]:
    if not force_refresh:
        cached = cache.get(JWKS_CACHE_KEY)
        if isinstance(cached, list) and cached:
            return cached
    try:
        resp = httpx.get(GOOGLE_JWKS_URL, timeout=10.0)
        resp.raise_for_status()
        keys = resp.json().get("keys")
    except Exception as exc:
        raise GoogleAuthError(
            "No se pudieron obtener las llaves públicas de Google. Intenta nuevamente.",
            status_code=502,
            reason="jwks_fetch_failed",
        ) from exc

    if not isinstance(keys, list) or not keys:
        raise GoogleAuthError(
            "Respuesta inválida de llaves públicas de Google.",
            status_code=502,
            reason="jwks_invalid",
        )
    cache.set(JWKS_CACHE_KEY, keys, timeout=JWKS_CACHE_TTL_SECONDS)
    return keys


def _find_jwk(kid: str) -> dict:
    keys = _fetch_google_jwks(force_refresh=False)
    for key in keys:
        if key.get("kid") == kid:
            return key
    # Rotación de llaves: refrescar una vez antes de rechazar.
    keys = _fetch_google_jwks(force_refresh=True)
    for key in keys:
        if key.get("kid") == kid:
            return key
    raise GoogleAuthError(
        "No se pudo verificar la firma del token de Google.",
        status_code=401,
        reason="jwk_not_found",
    )


def verify_google_id_token(id_token: str, *, expected_nonce: str) -> GoogleIdentity:
    """Verifica firma RS256, audiencia, emisor, expiración y nonce del id_token de Google."""
    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.PyJWTError as exc:
        raise GoogleAuthError(
            "Token de identidad de Google malformado.",
            status_code=401,
            reason="id_token_malformed",
        ) from exc

    kid = header.get("kid")
    alg = header.get("alg")
    if not kid or alg != "RS256":
        raise GoogleAuthError(
            "Algoritmo o identificador de llave de Google no válido.",
            status_code=401,
            reason="id_token_header_invalid",
        )

    jwk_dict = _find_jwk(kid)
    public_key = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(jwk_dict))

    try:
        claims = jwt.decode(
            id_token,
            key=public_key,
            algorithms=["RS256"],
            audience=settings.GOOGLE_OAUTH_CLIENT_ID,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            leeway=30,
        )
    except jwt.PyJWTError as exc:
        raise GoogleAuthError(
            "No se pudo validar el token de identidad de Google.",
            status_code=401,
            reason="id_token_invalid",
        ) from exc

    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise GoogleAuthError(
            "El emisor del token de Google no es válido.",
            status_code=401,
            reason="id_token_issuer_invalid",
        )

    if not expected_nonce or claims.get("nonce") != expected_nonce:
        raise GoogleAuthError(
            "La verificación de seguridad (nonce) de Google no coincide.",
            status_code=401,
            reason="id_token_nonce_mismatch",
        )

    sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    email_verified = claims.get("email_verified") is True
    if not sub or not email:
        raise GoogleAuthError(
            "Google no devolvió el identificador o correo de la cuenta.",
            status_code=400,
            reason="id_token_claims_missing",
        )
    if not email_verified:
        raise GoogleAuthError(
            "Tu correo electrónico en Google debe estar verificado para acceder a Cible.",
            status_code=403,
            reason="email_not_verified",
        )

    return GoogleIdentity(
        sub=sub,
        email=email,
        email_verified=True,
        name=str(claims.get("name") or "").strip(),
        picture=str(claims.get("picture") or "").strip(),
    )


def exchange_code_for_identity(
    *,
    code: str,
    redirect_uri: str,
    code_verifier: str,
    expected_nonce: str,
) -> GoogleIdentity:
    """Intercambia el código de autorización con Google y verifica el id_token devuelto."""
    if not is_google_oauth_enabled():
        raise GoogleAuthError(
            "La autenticación con Google no está configurada en esta instancia.",
            status_code=503,
            reason="google_not_configured",
        )

    clean_code = (code or "").strip()
    if not clean_code:
        raise GoogleAuthError(
            "Falta el código de autorización de Google.",
            status_code=400,
            reason="code_missing",
        )

    try:
        resp = httpx.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": clean_code,
                "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
                "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": code_verifier,
            },
            timeout=10.0,
        )
    except Exception as exc:
        raise GoogleAuthError(
            "No se pudo contactar a Google para validar tu inicio de sesión.",
            status_code=502,
            reason="token_exchange_network_error",
        ) from exc

    if resp.status_code != 200:
        raise GoogleAuthError(
            "Google rechazó el código de autorización. Intenta iniciar sesión nuevamente.",
            status_code=401,
            reason="token_exchange_rejected",
        )

    body = resp.json()
    id_token = body.get("id_token")
    if not id_token or not isinstance(id_token, str):
        raise GoogleAuthError(
            "Google no devolvió un token de identidad válido.",
            status_code=502,
            reason="id_token_missing",
        )

    return verify_google_id_token(id_token, expected_nonce=expected_nonce)


def create_2fa_challenge(
    *,
    user_id: int,
    google_sub: str,
    google_email: str,
    should_link: bool,
) -> str:
    """Crea un reto temporal de 2FA tras validar la identidad de Google."""
    token = secrets.token_urlsafe(32)
    cache.set(
        f"{CHALLENGE_2FA_CACHE_PREFIX}{token}",
        {
            "user_id": user_id,
            "google_sub": google_sub,
            "google_email": google_email,
            "should_link": should_link,
            "attempts": 0,
        },
        timeout=CHALLENGE_2FA_TTL_SECONDS,
    )
    return token


def get_2fa_challenge(token: str) -> dict | None:
    clean = (token or "").strip()
    if not clean:
        return None
    data = cache.get(f"{CHALLENGE_2FA_CACHE_PREFIX}{clean}")
    return data if isinstance(data, dict) else None


def record_2fa_challenge_failure(token: str, data: dict) -> bool:
    """Incrementa intentos fallidos; devuelve True si el reto se agotó y fue invalidado."""
    key = f"{CHALLENGE_2FA_CACHE_PREFIX}{token.strip()}"
    attempts = int(data.get("attempts", 0)) + 1
    if attempts >= CHALLENGE_2FA_MAX_ATTEMPTS:
        cache.delete(key)
        return True
    updated = {**data, "attempts": attempts}
    cache.set(key, updated, timeout=CHALLENGE_2FA_TTL_SECONDS)
    return False


def delete_2fa_challenge(token: str) -> None:
    clean = (token or "").strip()
    if clean:
        cache.delete(f"{CHALLENGE_2FA_CACHE_PREFIX}{clean}")
