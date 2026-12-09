from datetime import date

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.campaigns import services
from apps.campaigns.models import (
    Campaign,
    CsatResponse,
    CsatSettings,
    Sequence,
    Template,
    TipoEncuesta,
    ZonaHorariaRegla,
)
from apps.campaigns.serializers import (
    AudienciaEntradaSerializer,
    AudienciaSerializer,
    CampaignSerializer,
    CampaignSettingsSerializer,
    CsatSerializer,
    CsatSettingsSerializer,
    MetricasCampanaSerializer,
    ReporteCsatSerializer,
    ReporteSLASerializer,
    ReporteTiemposSerializer,
    SequenceSerializer,
    TemplateSerializer,
    TendenciaEncuestasSerializer,
    ZonaHorariaReglaSerializer,
)
from apps.channels.models import Channel
from apps.contacts.models import Contact, ContactTag
from apps.core.permissions import HasPermissionCode
from apps.core.viewsets import (
    OrgScopedAPIView,
    OrgScopedMixin,
    OrgScopedModelViewSet,
    OrgScopedReadOnlyModelViewSet,
)

VER, GESTIONAR = "campanas:campana:ver", "campanas:campana:gestionar"


class _OrgViewSet(OrgScopedModelViewSet):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": VER, "retrieve": VER, "create": GESTIONAR, "update": GESTIONAR,
        "partial_update": GESTIONAR, "destroy": GESTIONAR,
    }


class TemplateViewSet(OrgScopedReadOnlyModelViewSet):
    org_model = Template
    serializer_class = TemplateSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {"list": VER, "retrieve": VER, "sincronizar": GESTIONAR}

    @action(detail=False, methods=["post"], url_path="sincronizar")
    def sincronizar(self, request):
        canal = get_object_or_404(
            Channel,
            pk=request.data.get("canal"),
            organizacion_id=self.get_organizacion_id(),
            tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
        )
        return Response(services.sincronizar_plantillas(canal))


class CampaignViewSet(_OrgViewSet):
    model = Campaign
    serializer_class = CampaignSerializer
    permission_code_map = {
        **_OrgViewSet.permission_code_map,
        "lanzar": GESTIONAR, "pausar": GESTIONAR, "cancelar": GESTIONAR, "programar": GESTIONAR,
        "audiencia": VER, "metricas": VER,
    }

    @extend_schema(request=AudienciaEntradaSerializer, responses=AudienciaSerializer)
    @action(detail=False, methods=["post"])
    def audiencia(self, request):
        """Conteo previo de la audiencia según etiquetas incluidas/excluidas."""
        e = AudienciaEntradaSerializer(data=request.data)
        e.is_valid(raise_exception=True)
        org = self.get_organizacion()
        etiquetas = ContactTag.objects.filter(organizacion=org)
        incluir = list(etiquetas.filter(id__in=e.validated_data["etiquetas"]).values_list("id", flat=True))
        excluir = list(etiquetas.filter(id__in=e.validated_data["etiquetas_excluir"]).values_list("id", flat=True))
        return Response(services.conteo_audiencia(org, incluir, excluir))

    @extend_schema(responses=MetricasCampanaSerializer)
    @action(detail=True, methods=["get"])
    def metricas(self, request, pk=None):
        return Response(services.metricas_campana(self.get_object()))

    def _cambiar(self, campana, desde, a):
        if campana.estado not in desde:
            return Response({"detail": f"No válido desde estado {campana.estado}."}, status=409)
        campana.estado = a
        campana.save(update_fields=["estado"])
        return Response(self.get_serializer(campana).data)

    @action(detail=True, methods=["post"])
    def lanzar(self, request, pk=None):
        c = self.get_object()
        if c.estado not in (Campaign.Estado.BORRADOR, Campaign.Estado.PROGRAMADA, Campaign.Estado.PAUSADA):
            return Response({"detail": f"No válido desde estado {c.estado}."}, status=409)
        services.iniciar_campana(c)
        services.encolar_lote(c.id)
        c.refresh_from_db()
        return Response(self.get_serializer(c).data)

    @action(detail=True, methods=["post"])
    def programar(self, request, pk=None):
        c = self.get_object()
        if not c.programada_en:
            return Response({"programada_en": ["Define la fecha de envío."]}, status=400)
        return self._cambiar(c, (Campaign.Estado.BORRADOR,), Campaign.Estado.PROGRAMADA)

    @action(detail=True, methods=["post"])
    def pausar(self, request, pk=None):
        return self._cambiar(self.get_object(), (Campaign.Estado.EN_CURSO,), Campaign.Estado.PAUSADA)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        return self._cambiar(
            self.get_object(),
            (Campaign.Estado.BORRADOR, Campaign.Estado.PROGRAMADA, Campaign.Estado.EN_CURSO, Campaign.Estado.PAUSADA),
            Campaign.Estado.CANCELADA,
        )


class ZonaHorariaReglaViewSet(_OrgViewSet):
    """Reglas país → zona horaria para el envío a hora local del contacto."""

    model = ZonaHorariaRegla
    serializer_class = ZonaHorariaReglaSerializer


class SequenceViewSet(_OrgViewSet):
    model = Sequence
    serializer_class = SequenceSerializer
    permission_code_map = {**_OrgViewSet.permission_code_map, "inscribir": GESTIONAR}

    @action(detail=True, methods=["post"])
    def inscribir(self, request, pk=None):
        seq = self.get_object()
        ids = request.data.get("contactos") or []
        contactos = Contact.objects.filter(organizacion_id=request.user.organizacion_id, id__in=ids)
        for c in contactos:
            services.inscribir(seq, c)
        return Response({"inscritos": contactos.count()}, status=status.HTTP_200_OK)


class CsatViewSet(OrgScopedMixin, mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    org_model = CsatResponse
    serializer_class = CsatSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {"list": "reportes:tablero:ver", "create": "inbox:conversacion:responder"}


class ConfigView(OrgScopedAPIView):
    """Límites anti-ban (mensajes por minuto, reintentos) editables en BD."""

    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {"GET": VER, "PUT": GESTIONAR}
    serializer_class = CampaignSettingsSerializer

    def get(self, request):
        cfg = services.config_org(self.get_organizacion())
        return Response(CampaignSettingsSerializer(cfg).data)

    def put(self, request):
        cfg = services.config_org(self.get_organizacion())
        s = CampaignSettingsSerializer(cfg, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


class CsatConfigView(OrgScopedAPIView):
    """Encuesta CSAT automática: activar, texto y plantilla, en BD."""

    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {"GET": VER, "PUT": GESTIONAR}
    serializer_class = CsatSettingsSerializer

    def _cfg(self, request):
        return CsatSettings.objects.get_or_create(organizacion=self.get_organizacion())[0]

    def get(self, request):
        return Response(CsatSettingsSerializer(self._cfg(request), context={"request": request}).data)

    def put(self, request):
        s = CsatSettingsSerializer(
            self._cfg(request), data=request.data, partial=True, context={"request": request}
        )
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


_PARAMS_FECHA = [
    OpenApiParameter("desde", str, description="Fecha ISO YYYY-MM-DD"),
    OpenApiParameter("hasta", str, description="Fecha ISO YYYY-MM-DD"),
]


class ReporteView(OrgScopedAPIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "reportes:tablero:ver"
    funcion = None

    @extend_schema(parameters=_PARAMS_FECHA)
    def get(self, request):
        try:
            desde = date.fromisoformat(request.query_params["desde"]) if "desde" in request.query_params else None
            hasta = date.fromisoformat(request.query_params["hasta"]) if "hasta" in request.query_params else None
        except ValueError:
            return Response({"detail": "Fechas en formato ISO (YYYY-MM-DD)."}, status=400)
        return Response(type(self).funcion(self.get_organizacion(), desde, hasta))


@extend_schema(responses=ReporteSLASerializer)
class ReporteSLAView(ReporteView):
    funcion = staticmethod(services.reporte_sla)


@extend_schema(responses=ReporteTiemposSerializer)
class ReporteTiemposView(ReporteView):
    funcion = staticmethod(services.reporte_tiempos_respuesta)


@extend_schema(responses=ReporteCsatSerializer)
class ReporteCsatView(ReporteView):
    funcion = staticmethod(services.reporte_csat)


class TendenciaEncuestasView(ReporteView):
    """Tendencia CSAT/NPS por periodo y por asesor."""

    @extend_schema(
        parameters=[
            *_PARAMS_FECHA,
            OpenApiParameter("tipo", str, enum=[t.value for t in TipoEncuesta]),
            OpenApiParameter("agrupar", str, enum=["semana", "mes"]),
        ],
        responses=TendenciaEncuestasSerializer,
    )
    def get(self, request):
        tipo = request.query_params.get("tipo", TipoEncuesta.CSAT)
        agrupar = request.query_params.get("agrupar", "semana")
        if tipo not in TipoEncuesta.values or agrupar not in ("semana", "mes"):
            return Response({"detail": "Parámetros tipo/agrupar no válidos."}, status=400)
        try:
            desde = date.fromisoformat(request.query_params["desde"]) if "desde" in request.query_params else None
            hasta = date.fromisoformat(request.query_params["hasta"]) if "hasta" in request.query_params else None
        except ValueError:
            return Response({"detail": "Fechas en formato ISO (YYYY-MM-DD)."}, status=400)
        return Response(services.tendencia_encuestas(self.get_organizacion(), tipo, desde, hasta, agrupar))
