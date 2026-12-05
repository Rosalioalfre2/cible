"""Autenticación JWT con `org_id`, bloqueo de organizaciones suspendidas y vínculo de contexto."""

from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.tenancy import bind_request_org

# Rutas permitidas mientras la contraseña sea temporal.
RUTAS_CON_PASSWORD_TEMPORAL = {
    "/api/core/auth/me/",
    "/api/core/auth/change-password/",
    "/api/core/auth/logout/",
}


def emitir_refresh_token(user) -> RefreshToken:
    """Refresh token con `org_id`; el access token hereda el claim al derivarse."""
    refresh = RefreshToken.for_user(user)
    refresh["org_id"] = user.organizacion_id
    return refresh


class OrganizationJWTAuthentication(JWTAuthentication):
    """Extiende JWTAuthentication para:

    1. Rechazar (401) tokens cuyo `org_id` no coincide con `user.organizacion_id`.
    2. Bloquear peticiones autenticadas de usuarios cuya organización esté suspendida (403).
    3. Vincular `request.organizacion` y el `contextvar` desde el inicio del ciclo DRF.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, validated_token = result
        if validated_token.get("org_id") != user.organizacion_id:
            raise AuthenticationFailed("Sesión inválida. Inicia sesión nuevamente.")
        if (
            user.debe_cambiar_password
            and not validated_token.get("soporte_por")
            and request.path not in RUTAS_CON_PASSWORD_TEMPORAL
        ):
            raise PermissionDenied("Debes cambiar tu contraseña temporal antes de continuar.")
        if user.organizacion_id:
            org = user.organizacion
            if not org or not org.activo:
                raise PermissionDenied(
                    "Tu organización se encuentra suspendida. Contacta al administrador de la plataforma."
                )
            bind_request_org(request, org)
            raw_req = getattr(request, "_request", None)
            if raw_req is not None:
                bind_request_org(raw_req, org)
        else:
            request.organizacion = None
        return user, validated_token


class OrganizationJWTScheme(SimpleJWTScheme):
    target_class = "apps.core.authentication.OrganizationJWTAuthentication"
    name = "jwtAuth"
