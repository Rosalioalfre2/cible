from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.audit import registrar_evento_seguridad
from apps.core.permissions import HasPermissionCode
from apps.social import services
from apps.social.models import Comment, CommentRule, ScheduledPost
from apps.social.serializers import (
    CommentReplySerializer,
    CommentRuleSerializer,
    CommentSerializer,
    ScheduledPostSerializer,
)


class _OrgMixin:
    model = None
    permission_classes = [IsAuthenticated, HasPermissionCode]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.model.objects.none()
        return self.model.objects.filter(organizacion_id=self.request.user.organizacion_id)

    def perform_create(self, serializer):
        serializer.save(organizacion=self.request.user.organizacion)


def _bad_gateway(res):
    return Response({"detail": f"Meta rechazó la operación: {res.error}"}, status=502)


class CommentViewSet(_OrgMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    model = Comment
    serializer_class = CommentSerializer
    permission_code_map = {
        "list": "social:comentario:ver", "retrieve": "social:comentario:ver",
        "ocultar": "social:comentario:moderar", "mostrar": "social:comentario:moderar",
        "eliminar": "social:comentario:moderar", "responder": "social:comentario:moderar",
    }

    def get_queryset(self):
        qs = super().get_queryset().select_related("canal", "regla")
        p = self.request.query_params
        if p.get("canal"):
            qs = qs.filter(canal_id=p["canal"])
        if p.get("estado"):
            qs = qs.filter(estado=p["estado"])
        if p.get("respondido") in ("true", "false"):
            qs = qs.filter(respondido_en__isnull=(p["respondido"] == "false"))
        if p.get("search"):
            qs = qs.filter(texto__icontains=p["search"])
        return qs

    def _moderar(self, request, accion):
        c = self.get_object()
        res = services.moderar(c, accion)
        if not res.ok:
            return _bad_gateway(res)
        registrar_evento_seguridad(request, evento=f"COMMENT_{accion.upper()}", detalle={"comentario_id": c.id})
        return Response(self.get_serializer(c).data)

    @extend_schema(request=None, responses=CommentSerializer)
    @action(detail=True, methods=["post"])
    def ocultar(self, request, pk=None):
        return self._moderar(request, "ocultar")

    @extend_schema(request=None, responses=CommentSerializer)
    @action(detail=True, methods=["post"])
    def mostrar(self, request, pk=None):
        return self._moderar(request, "mostrar")

    @extend_schema(request=None, responses=CommentSerializer)
    @action(detail=True, methods=["post"])
    def eliminar(self, request, pk=None):
        return self._moderar(request, "eliminar")

    @extend_schema(request=CommentReplySerializer, responses=CommentSerializer)
    @action(detail=True, methods=["post"])
    def responder(self, request, pk=None):
        c = self.get_object()
        s = CommentReplySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        res = services.responder_comentario(c, s.validated_data["texto"])
        if not res.ok:
            return _bad_gateway(res)
        return Response(self.get_serializer(c).data)


class CommentRuleViewSet(_OrgMixin, viewsets.ModelViewSet):
    model = CommentRule
    serializer_class = CommentRuleSerializer
    permission_code_map = {
        "list": "social:regla:ver", "retrieve": "social:regla:ver", "create": "social:regla:gestionar",
        "update": "social:regla:gestionar", "partial_update": "social:regla:gestionar",
        "destroy": "social:regla:gestionar",
    }


class ScheduledPostViewSet(_OrgMixin, viewsets.ModelViewSet):
    model = ScheduledPost
    serializer_class = ScheduledPostSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    permission_code_map = {
        "list": "social:publicacion:ver", "retrieve": "social:publicacion:ver",
        **{a: "social:publicacion:gestionar" for a in (
            "create", "update", "partial_update", "destroy", "cancelar", "publicar_ahora")},
    }

    def get_queryset(self):
        qs = super().get_queryset().select_related("canal")
        p = self.request.query_params
        if p.get("canal"):
            qs = qs.filter(canal_id=p["canal"])
        if p.get("estado"):
            qs = qs.filter(estado=p["estado"])
        desde, hasta = parse_datetime(p.get("desde", "")), parse_datetime(p.get("hasta", ""))
        if desde:
            qs = qs.filter(programada_en__gte=desde)
        if hasta:
            qs = qs.filter(programada_en__lte=hasta)
        return qs

    def perform_create(self, serializer):
        serializer.save(organizacion=self.request.user.organizacion, creado_por=self.request.user)

    def destroy(self, request, *args, **kwargs):
        if self.get_object().estado == ScheduledPost.Estado.PUBLICANDO:
            return Response({"detail": "La publicación se está enviando."}, status=409)
        return super().destroy(request, *args, **kwargs)

    @extend_schema(request=None, responses=ScheduledPostSerializer)
    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        p = self.get_object()
        if p.estado not in (ScheduledPost.Estado.PROGRAMADA, ScheduledPost.Estado.BORRADOR, ScheduledPost.Estado.FALLIDA):
            return Response({"detail": f"No se puede cancelar desde estado {p.estado}."}, status=409)
        p.estado = ScheduledPost.Estado.CANCELADA
        p.save(update_fields=["estado"])
        return Response(self.get_serializer(p).data)

    @extend_schema(request=None, responses=ScheduledPostSerializer)
    @action(detail=True, methods=["post"], url_path="publicar-ahora")
    def publicar_ahora(self, request, pk=None):
        p = self.get_object()
        if p.estado not in (ScheduledPost.Estado.PROGRAMADA, ScheduledPost.Estado.BORRADOR, ScheduledPost.Estado.FALLIDA):
            return Response({"detail": f"No se puede publicar desde estado {p.estado}."}, status=409)
        p.estado, p.programada_en, p.intentos = ScheduledPost.Estado.PROGRAMADA, timezone.now(), 0
        p.save(update_fields=["estado", "programada_en", "intentos"])
        services.publicar_post(p.id)
        p.refresh_from_db()
        return Response(self.get_serializer(p).data)
