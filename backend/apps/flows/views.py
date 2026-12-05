from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import registrar_evento_seguridad
from apps.core.permissions import HasPermissionCode, require_permission

from . import engine
from .graph import catalogo, validar_grafo
from .models import Flow, FlowRun, FlowVersion
from .serializers import (
    FlowRunSerializer,
    FlowSerializer,
    FlowVersionResumenSerializer,
    FlowVersionSerializer,
    ProcesarEventoSerializer,
    RestaurarSerializer,
    SimularSerializer,
)

VER, GESTIONAR = "flujos:flujo:ver", "flujos:flujo:gestionar"


class FlowViewSet(viewsets.ModelViewSet):
    serializer_class = FlowSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": VER, "retrieve": VER, "versiones": VER, "version": VER, "ejecuciones": VER, "validar": VER,
        "create": GESTIONAR, "update": GESTIONAR, "partial_update": GESTIONAR,
        "destroy": GESTIONAR, "publicar": GESTIONAR, "desactivar": GESTIONAR,
        "restaurar": GESTIONAR, "simular": GESTIONAR,
    }

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Flow.objects.none()
        qs = Flow.objects.filter(organizacion_id=self.request.user.organizacion_id)
        q = self.request.query_params.get("search", "").strip()
        return qs.filter(nombre__icontains=q) if q else qs

    def _audit(self, accion, flow, **extra):
        registrar_evento_seguridad(
            self.request, evento=f"FLOW_{accion}", usuario=self.request.user,
            organizacion=self.request.user.organizacion,
            detalle={"flujo_id": flow.pk, "nombre": flow.nombre, **extra})

    def perform_create(self, serializer):
        with transaction.atomic():
            flow = serializer.save(organizacion=self.request.user.organizacion,
                                   creado_por=self.request.user)
            self._nueva_version(flow, {"nodes": [], "edges": []}, "Versión inicial")
        self._audit("CREATED", flow)

    def perform_update(self, serializer):
        self._audit("UPDATED", serializer.save())

    def perform_destroy(self, instance):
        self._audit("DELETED", instance)
        instance.delete()

    def _nueva_version(self, flow, grafo, nota=""):
        # Bloquea el flujo para que dos guardados simultáneos no repitan número.
        Flow.objects.select_for_update().filter(pk=flow.pk).first()
        n = (flow.versiones.aggregate(m=Max("numero"))["m"] or 0) + 1
        return FlowVersion.objects.create(flow=flow, numero=n, grafo=grafo, nota=nota,
                                          creado_por=self.request.user)

    def _version(self, flow, numero):
        v = flow.versiones.filter(numero=numero).first()
        if not v:
            raise ValidationError({"numero": "La versión no existe."})
        return v

    @extend_schema(methods=["GET"], responses=FlowVersionResumenSerializer(many=True))
    @extend_schema(methods=["POST"], request=FlowVersionSerializer, responses=FlowVersionSerializer)
    @action(detail=True, methods=["get", "post"], url_path="versiones")
    def versiones(self, request, pk=None):
        flow = self.get_object()
        if request.method == "GET":
            return Response(FlowVersionResumenSerializer(flow.versiones.all(), many=True).data)
        if request.user.has_perm_code(GESTIONAR) is False:
            return Response({"detail": "No tienes permisos para realizar esta acción.",
                             "errors": {}}, status=403)
        s = FlowVersionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        with transaction.atomic():
            v = self._nueva_version(flow, s.validated_data["grafo"], s.validated_data.get("nota", ""))
        self._audit("VERSION_CREATED", flow, numero=v.numero)
        return Response(FlowVersionSerializer(v).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=FlowVersionSerializer)
    @action(detail=True, methods=["get"], url_path=r"versiones/(?P<numero>\d+)")
    def version(self, request, pk=None, numero=None):
        return Response(FlowVersionSerializer(self._version(self.get_object(), numero)).data)

    @extend_schema(request=None, responses=FlowSerializer)
    @action(detail=True, methods=["post"], url_path=r"versiones/(?P<numero>\d+)/publicar")
    def publicar(self, request, pk=None, numero=None):
        flow = self.get_object()
        v = self._version(flow, numero)
        errores = validar_grafo(v.grafo)
        if errores:
            raise ValidationError({"grafo": errores})
        with transaction.atomic():
            flow.versiones.filter(estado=FlowVersion.Estado.PUBLICADA).update(
                estado=FlowVersion.Estado.ARCHIVADA)
            v.estado, v.publicada_en = FlowVersion.Estado.PUBLICADA, timezone.now()
            v.save(update_fields=["estado", "publicada_en"])
            flow.version_activa, flow.activo = v, True
            flow.save(update_fields=["version_activa", "activo", "actualizado_en"])
        self._audit("PUBLISHED", flow, numero=v.numero)
        return Response(self.get_serializer(flow).data)

    @extend_schema(request=None, responses=FlowSerializer)
    @action(detail=True, methods=["post"])
    def desactivar(self, request, pk=None):
        flow = self.get_object()
        flow.activo = False
        flow.save(update_fields=["activo", "actualizado_en"])
        self._audit("DEACTIVATED", flow)
        return Response(self.get_serializer(flow).data)

    @extend_schema(request=RestaurarSerializer, responses=FlowVersionSerializer)
    @action(detail=True, methods=["post"])
    def restaurar(self, request, pk=None):
        """Crea un borrador nuevo copiando una versión anterior (el historial no se reescribe)."""
        flow = self.get_object()
        s = RestaurarSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        origen = self._version(flow, s.validated_data["numero"])
        with transaction.atomic():
            v = self._nueva_version(flow, origen.grafo, f"Restaurada desde la versión {origen.numero}")
        self._audit("VERSION_RESTORED", flow, desde=origen.numero, numero=v.numero)
        return Response(FlowVersionSerializer(v).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={200: dict})
    @action(detail=True, methods=["get"], url_path=r"versiones/(?P<numero>\d+)/validar")
    def validar(self, request, pk=None, numero=None):
        errores = validar_grafo(self._version(self.get_object(), numero).grafo)
        return Response({"valido": not errores, "errores": errores})

    @extend_schema(request=SimularSerializer, responses={200: dict})
    @action(detail=True, methods=["post"])
    def simular(self, request, pk=None):
        flow = self.get_object()
        s = SimularSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if "grafo" in d:
            grafo = d["grafo"]
        else:
            v = (self._version(flow, d["numero"]) if "numero" in d else flow.versiones.first())
            errores = validar_grafo(v.grafo)
            if errores:
                raise ValidationError({"grafo": errores})
            grafo = v.grafo
        return Response(engine.simular(grafo, d["mensajes"], d["contexto"], flow=flow))

    @extend_schema(responses=FlowRunSerializer(many=True))
    @action(detail=True, methods=["get"])
    def ejecuciones(self, request, pk=None):
        qs = self.get_object().ejecuciones.select_related("flow", "version")[:100]
        return Response(FlowRunSerializer(qs, many=True).data)


class FlowRunViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = FlowRunSerializer
    permission_classes = [IsAuthenticated, require_permission(VER)]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return FlowRun.objects.none()
        qs = FlowRun.objects.filter(
            flow__organizacion_id=self.request.user.organizacion_id
        ).select_related("flow", "version")
        p = self.request.query_params
        if p.get("estado"):
            qs = qs.filter(estado=p["estado"])
        if p.get("conversacion_id"):
            qs = qs.filter(conversacion_id=p["conversacion_id"])
        return qs


class CatalogoView(APIView):
    permission_classes = [IsAuthenticated, require_permission(VER)]

    @extend_schema(responses={200: dict})
    def get(self, request):
        return Response(catalogo())


class ProcesarEventoView(APIView):
    """Entrada manual para pruebas e integración: hace lo mismo que inbox al recibir un mensaje."""

    permission_classes = [IsAuthenticated, require_permission(GESTIONAR)]

    @extend_schema(request=ProcesarEventoSerializer, responses={200: FlowRunSerializer})
    def post(self, request):
        s = ProcesarEventoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        run = engine.procesar_evento(
            request.user.organizacion, {"tipo": d["tipo"], "texto": d["texto"]},
            contacto_id=d.get("contacto_id"), conversacion_id=d.get("conversacion_id"))
        if not run:
            return Response({"detail": "Ningún flujo activo coincide con el evento.", "errors": {}},
                            status=status.HTTP_404_NOT_FOUND)
        run.refresh_from_db()
        return Response(FlowRunSerializer(run).data)
