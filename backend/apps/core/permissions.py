from rest_framework.permissions import BasePermission

PLATFORM_ONLY_PERMISSIONS: frozenset[str] = frozenset({"core:respaldo:ver"})


def is_platform_only_permission(code: str) -> bool:
    """Indica si un código de permiso es exclusivo del administrador de plataforma."""
    return bool(code) and (code in PLATFORM_ONLY_PERMISSIONS or code.startswith("plataforma:"))


class IsPlatformAdmin(BasePermission):
    """Solo permite acceso al administrador de plataforma (`is_superuser=True` y `organizacion=None`)."""

    message = "Esta acción está reservada al administrador de la plataforma."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.es_admin_plataforma)


class PlatformAdminConTOTP(IsPlatformAdmin):
    """Administrador de plataforma con 2FA (TOTP) confirmado: obligatorio para operar la plataforma."""

    def has_permission(self, request, view) -> bool:
        if not super().has_permission(request, view):
            return False
        from django_otp.plugins.otp_totp.models import TOTPDevice

        if TOTPDevice.objects.filter(user=request.user, confirmed=True).exists():
            return True
        self.message = (
            "La doble verificación (2FA) es obligatoria para el administrador de plataforma. "
            "Actívala en tu perfil de seguridad."
        )
        return False


class HasActiveOrganization(BasePermission):
    """Exige que el usuario autenticado pertenezca a una organización activa (si no, 403)."""

    message = "Esta acción requiere pertenecer a una organización activa."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if not user.organizacion_id:
            self.message = "Tu cuenta no está asociada a una organización."
            return False
        org = user.organizacion
        if not org or not org.activo:
            self.message = (
                "Tu organización se encuentra suspendida. Contacta al administrador de la plataforma."
            )
            return False
        from apps.core.tenancy import bind_request_org

        bind_request_org(request, org)
        raw_req = getattr(request, "_request", None)
        if raw_req is not None:
            bind_request_org(raw_req, org)
        return True


class HasPermissionCode(BasePermission):
    """Permiso DRF basado en códigos `modulo:entidad:accion` almacenados en PostgreSQL."""

    message = "No tienes permisos para realizar esta acción."

    def __init__(self, code: str | None = None):
        self.code = code

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.organizacion_id:
            org = user.organizacion
            if not org or not org.activo:
                self.message = (
                    "Tu organización se encuentra suspendida. Contacta al administrador de la plataforma."
                )
                return False
        code = self.code
        if not code:
            perm_map = getattr(view, "permission_code_map", None)
            if isinstance(perm_map, dict):
                code = perm_map.get(getattr(view, "action", None)) or perm_map.get(request.method)
            else:
                code = getattr(view, "permission_code", None)
        if not code:
            return True
        return user.has_perm_code(code)


def require_permission(code: str):
    """Factory conveniente para usar en `permission_classes = [require_permission('...')]`."""

    class _DynamicPermission(HasPermissionCode):
        def __init__(self):
            super().__init__(code=code)

    _DynamicPermission.__name__ = f"Perm_{code.replace(':', '_')}"
    return _DynamicPermission
