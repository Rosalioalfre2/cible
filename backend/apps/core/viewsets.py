"""Clases base comunes para ViewSets y APIViews aislados por organización.

Eliminan los filtros manuales repetidos (`organizacion_id=request.user.organizacion_id`),
bloquean con 403 a usuarios sin organización o de organizaciones suspendidas, y vinculan
el `contextvar` de organización para que `OrgScopedManager` refuerce el aislamiento.
"""

from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.permissions import HasActiveOrganization, HasPermissionCode
from apps.core.tenancy import bind_request_org, cleanup_request_org


class OrgScopedMixin:
    """Mixin base para vistas y ViewSets que operan dentro de una organización."""

    org_model = None
    org_lookup: str = "organizacion_id"
    org_auto_assign: bool = True
    permission_classes = [IsAuthenticated, HasActiveOrganization, HasPermissionCode]

    def get_permissions(self):
        perms = list(super().get_permissions())
        if not any(isinstance(p, HasActiveOrganization) for p in perms):
            insert_at = 1 if perms and isinstance(perms[0], IsAuthenticated) else 0
            perms.insert(insert_at, HasActiveOrganization())
        return perms

    def get_organizacion(self):
        user = getattr(self.request, "user", None)
        if not user or not user.is_authenticated or not user.organizacion_id:
            raise PermissionDenied("Tu cuenta no está asociada a una organización.")
        org = user.organizacion
        if not org or not org.activo:
            raise PermissionDenied(
                "Tu organización se encuentra suspendida. Contacta al administrador de la plataforma."
            )
        bind_request_org(self.request, org)
        raw_req = getattr(self.request, "_request", None)
        if raw_req is not None:
            bind_request_org(raw_req, org)
        return org

    def get_organizacion_id(self) -> int:
        return self.get_organizacion().id

    def finalize_response(self, request, response, *args, **kwargs):
        try:
            return super().finalize_response(request, response, *args, **kwargs)
        finally:
            cleanup_request_org(request)

    def _base_org_queryset(self):
        model = self.org_model or getattr(self, "modelo", None) or getattr(self, "model", None)
        if model is not None:
            return model.objects.all()
        if getattr(self, "queryset", None) is not None:
            return self.queryset.all()
        raise AssertionError(
            f"{type(self).__name__} debe definir `org_model` o `queryset`."
        )

    def get_queryset(self):
        base_qs = self._base_org_queryset()
        if getattr(self, "swagger_fake_view", False):
            return base_qs.none()
        return base_qs.filter(**{self.org_lookup: self.get_organizacion_id()})

    def perform_create(self, serializer):
        if self.org_auto_assign:
            serializer.save(organizacion=self.get_organizacion())
        else:
            serializer.save()


class OrgScopedModelViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    """ModelViewSet base aislado por organización."""


class OrgScopedReadOnlyModelViewSet(OrgScopedMixin, viewsets.ReadOnlyModelViewSet):
    """ReadOnlyModelViewSet base aislado por organización."""


class OrgScopedGenericViewSet(OrgScopedMixin, viewsets.GenericViewSet):
    """GenericViewSet base aislado por organización."""


class OrgScopedAPIView(OrgScopedMixin, APIView):
    """APIView base que exige organización activa y vincula el contexto."""
