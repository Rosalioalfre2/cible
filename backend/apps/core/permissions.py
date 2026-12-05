from rest_framework.permissions import BasePermission


class HasPermissionCode(BasePermission):
    """Permiso DRF basado en códigos `modulo:entidad:accion` almacenados en PostgreSQL."""

    message = "No tienes permisos para realizar esta acción."

    def __init__(self, code: str | None = None):
        self.code = code

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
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
