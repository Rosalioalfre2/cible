"""Middleware de contexto de organización.

Garantiza que `request.organizacion` y el `contextvar` de aislamiento estén
sincronizados para sesiones autenticadas y siempre se limpien al finalizar
cada petición (sin fugas entre peticiones en WSGI ni ASGI).
"""

from apps.core.tenancy import bind_request_org, cleanup_request_org


class OrganizationContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.organizacion = None
        request._org_context_tokens = []
        request._bound_org_id = None

        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            org_id = getattr(user, "organizacion_id", None)
            if org_id:
                org = user.organizacion
                if org and org.activo:
                    bind_request_org(request, org)

        try:
            return self.get_response(request)
        finally:
            cleanup_request_org(request)
