"""API de administración de plataforma (`/api/plataforma/`), solo para administradores de plataforma."""

from django.db import IntegrityError, transaction
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.core.audit import registrar_evento_seguridad
from apps.core.models import Organization
from apps.core.permissions import HasPermissionCode, PlatformAdminConTOTP
from apps.core.platform_serializers import (
    DominioSerializer,
    EntrarComoRequestSerializer,
    EntrarComoRespuestaSerializer,
    MetricasOrganizacionSerializer,
    OrganizacionAltaRespuestaSerializer,
    OrganizacionAltaSerializer,
    OrganizacionSerializer,
)
from apps.core.platform_services import (
    crear_organizacion,
    emitir_token_soporte,
    metricas_organizacion,
    primer_administrador,
)

VER = "plataforma:organizacion:ver"
GESTIONAR = "plataforma:organizacion:gestionar"
TAGS = ["Plataforma"]


class OrganizacionPlataformaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """CRUD de organizaciones sin borrado físico: se suspenden y reactivan."""

    queryset = Organization.objects.prefetch_related("dominios").order_by("id")
    serializer_class = OrganizacionSerializer
    permission_classes = [PlatformAdminConTOTP, HasPermissionCode]
    permission_code_map = {
        "list": VER, "retrieve": VER, "metricas": VER, "dominios_listar": VER,
        "create": GESTIONAR, "update": GESTIONAR, "partial_update": GESTIONAR,
        "suspender": GESTIONAR, "reactivar": GESTIONAR, "dominios_crear": GESTIONAR,
        "dominio_detalle": GESTIONAR, "entrar_como": GESTIONAR,
    }

    def _auditar(self, evento, org, **detalle):
        registrar_evento_seguridad(
            self.request, evento=evento, organizacion=org, detalle={"organizacion_id": org.id, **detalle}
        )

    @extend_schema(
        request=OrganizacionAltaSerializer, responses={201: OrganizacionAltaRespuestaSerializer}, tags=TAGS
    )
    def create(self, request, *args, **kwargs):
        ser = OrganizacionAltaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            org, admin, password = crear_organizacion(**ser.validated_data)
        except (ValueError, IntegrityError) as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        self._auditar("PLATAFORMA_ORG_CREADA", org, admin_email=admin.email)
        return Response(
            {
                "organizacion": OrganizacionSerializer(org).data,
                "administrador": {
                    "id": admin.id,
                    "email": admin.email,
                    "nombre_completo": admin.nombre_completo,
                    "password_temporal": password,
                },
            },
            status=status.HTTP_201_CREATED,
        )

    def perform_update(self, serializer):
        org = serializer.save()
        self._auditar("PLATAFORMA_ORG_EDITADA", org, campos=sorted(serializer.validated_data))

    def _cambiar_estado(self, estado, evento):
        org = self.get_object()
        org.estado = estado
        org.save(update_fields=["estado", "actualizado_en"])
        self._auditar(evento, org)
        return Response(OrganizacionSerializer(org).data)

    @extend_schema(request=None, responses=OrganizacionSerializer, tags=TAGS)
    @action(detail=True, methods=["post"])
    def suspender(self, request, pk=None):
        return self._cambiar_estado(Organization.Estado.SUSPENDIDA, "PLATAFORMA_ORG_SUSPENDIDA")

    @extend_schema(request=None, responses=OrganizacionSerializer, tags=TAGS)
    @action(detail=True, methods=["post"])
    def reactivar(self, request, pk=None):
        return self._cambiar_estado(Organization.Estado.ACTIVA, "PLATAFORMA_ORG_REACTIVADA")

    @extend_schema(responses=MetricasOrganizacionSerializer, tags=TAGS)
    @action(detail=True, methods=["get"])
    def metricas(self, request, pk=None):
        return Response(metricas_organizacion(self.get_object()))

    # --- dominios ---
    @extend_schema(responses=DominioSerializer(many=True), tags=TAGS)
    @action(detail=True, methods=["get"], url_path="dominios", url_name="dominios")
    def dominios_listar(self, request, pk=None):
        return Response(DominioSerializer(self.get_object().dominios.all(), many=True).data)

    @extend_schema(request=DominioSerializer, responses={201: DominioSerializer}, tags=TAGS)
    @dominios_listar.mapping.post
    def dominios_crear(self, request, pk=None):
        org = self.get_object()
        ser = DominioSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            if ser.validated_data.get("es_principal"):
                org.dominios.update(es_principal=False)
            dom = ser.save(organizacion=org)
        self._auditar("PLATAFORMA_DOMINIO_AGREGADO", org, dominio=dom.dominio)
        return Response(DominioSerializer(dom).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=DominioSerializer, responses={200: DominioSerializer, 204: None}, tags=TAGS)
    @action(
        detail=True, methods=["patch", "delete"], url_path=r"dominios/(?P<dominio_id>\d+)",
        url_name="dominio-detalle",
    )
    def dominio_detalle(self, request, pk=None, dominio_id=None):
        org = self.get_object()
        dom = org.dominios.filter(pk=dominio_id).first()
        if not dom:
            return Response({"detail": "Dominio no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if request.method == "DELETE":
            nombre = dom.dominio
            dom.delete()
            self._auditar("PLATAFORMA_DOMINIO_ELIMINADO", org, dominio=nombre)
            return Response(status=status.HTTP_204_NO_CONTENT)
        ser = DominioSerializer(dom, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            if ser.validated_data.get("es_principal"):
                org.dominios.exclude(pk=dom.pk).update(es_principal=False)
            dom = ser.save()
        self._auditar("PLATAFORMA_DOMINIO_EDITADO", org, dominio=dom.dominio)
        return Response(DominioSerializer(dom).data)

    @extend_schema(
        request=EntrarComoRequestSerializer, responses=EntrarComoRespuestaSerializer, tags=TAGS
    )
    @action(detail=True, methods=["post"], url_path="entrar-como", url_name="entrar-como")
    def entrar_como(self, request, pk=None):
        org = self.get_object()
        if not org.activo:
            raise ValidationError({"detail": "No se puede entrar a una organización suspendida."})
        ser = EntrarComoRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        destino = primer_administrador(org, ser.validated_data.get("usuario_id"))
        if not destino:
            return Response(
                {"detail": "La organización no tiene un usuario activo para entrar como soporte."},
                status=status.HTTP_404_NOT_FOUND,
            )
        access, expira = emitir_token_soporte(request.user, destino)
        self._auditar("PLATAFORMA_ENTRAR_COMO", org, usuario_destino_id=destino.id, expira_en=expira.isoformat())
        return Response(
            {
                "access": access,
                "expira_en": expira,
                "usuario_email": destino.email,
                "organizacion_id": org.id,
            }
        )
