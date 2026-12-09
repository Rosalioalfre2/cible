from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.channels.models import Channel
from apps.inbox.models import Conversation
from apps.core.audit import registrar_evento_seguridad
from apps.core.permissions import HasPermissionCode, require_permission
from apps.core.viewsets import (
    OrgScopedAPIView,
    OrgScopedGenericViewSet,
    OrgScopedModelViewSet,
    OrgScopedReadOnlyModelViewSet,
)

from . import copiloto, reports, services
from .adapters import AIError
from .models import (
    FUNCIONES_IA,
    AIPrompt,
    AIProviderConfig,
    AIReport,
    AITaskRoute,
    AIUsageLog,
    KnowledgeDocument,
)
from .serializers import (
    AIPromptSerializer,
    AIProviderConfigSerializer,
    AIReportSerializer,
    AITaskRouteSerializer,
    AIUsageLogSerializer,
    ArchivoIASerializer,
    ConversationSummarySerializer,
    BuscarConocimientoSerializer,
    GenerarReporteSerializer,
    KnowledgeDocumentSerializer,
    SimuladorEntradaSerializer,
    SimuladorSalidaSerializer,
    SugerenciasSerializer,
)

MAX_ARCHIVO = 25 * 1024 * 1024


def _error_ia(exc: AIError) -> Response:
    return Response({"detail": str(exc), "errors": {}}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)


class OrgScopedViewSet(OrgScopedModelViewSet):
    """ViewSet de IA basado en el ViewSet común por organización con auditoría."""

    evento = ""

    def _audit(self, accion, obj):
        registrar_evento_seguridad(
            self.request,
            evento=f"{self.evento}_{accion}",
            usuario=self.request.user,
            organizacion=self.get_organizacion(),
            detalle={"id": obj.pk, "nombre": str(obj)[:80]},
        )

    def perform_create(self, serializer):
        obj = serializer.save(organizacion=self.get_organizacion())
        self._audit("CREATED", obj)

    def perform_update(self, serializer):
        self._audit("UPDATED", serializer.save())

    def perform_destroy(self, instance):
        self._audit("DELETED", instance)
        instance.delete()


def _mapa(ver, gestionar):
    return {"list": ver, "retrieve": ver, "create": gestionar, "update": gestionar,
            "partial_update": gestionar, "destroy": gestionar}


class AIProviderViewSet(OrgScopedViewSet):
    modelo = AIProviderConfig
    evento = "AI_PROVIDER"
    serializer_class = AIProviderConfigSerializer
    permission_code_map = {**_mapa("ia:proveedor:ver", "ia:proveedor:gestionar"),
                           "probar": "ia:proveedor:gestionar"}

    @extend_schema(request=None, responses=SimuladorSalidaSerializer)
    @action(detail=True, methods=["post"])
    def probar(self, request, pk=None):
        """Envía un mensaje corto con el primer modelo del proveedor (mock si no hay API key)."""
        prov = self.get_object()
        modelo = (prov.modelos or [""])[0]
        if not modelo:
            return Response({"detail": "Agrega al menos un modelo al proveedor.", "errors": {}},
                            status=400)
        ruta = AITaskRoute(organizacion=prov.organizacion, funcion="simulador", proveedor=prov,
                           modelo=modelo, temperatura=0, max_tokens=64)
        try:
            out = services.ejecutar(
                prov.organizacion, "simulador",
                lambda ad, m, r: ad.chat([{"role": "user", "content": "Responde: OK"}], m,
                                         temperatura=0, max_tokens=64),
                usuario=request.user, ruta=ruta, clave="probar",
            )
        except AIError as exc:
            return _error_ia(exc)
        return Response(_salida(out))


class AITaskRouteViewSet(OrgScopedViewSet):
    modelo = AITaskRoute
    evento = "AI_ROUTE"
    serializer_class = AITaskRouteSerializer
    permission_code_map = _mapa("ia:proveedor:ver", "ia:proveedor:gestionar")

    def get_queryset(self):
        return super().get_queryset().select_related("proveedor", "fallback_proveedor")


class AIPromptViewSet(OrgScopedViewSet):
    modelo = AIPrompt
    evento = "AI_PROMPT"
    serializer_class = AIPromptSerializer
    permission_code_map = _mapa("ia:proveedor:ver", "ia:proveedor:gestionar")


class AIUsageViewSet(mixins.ListModelMixin, OrgScopedGenericViewSet):
    org_model = AIUsageLog
    serializer_class = AIUsageLogSerializer
    permission_classes = [IsAuthenticated, require_permission("ia:proveedor:ver")]

    def get_queryset(self):
        qs = super().get_queryset().select_related("proveedor")
        p = self.request.query_params
        if p.get("funcion"):
            qs = qs.filter(funcion=p["funcion"])
        if p.get("proveedor"):
            qs = qs.filter(proveedor_id=p["proveedor"])
        return qs


class KnowledgeDocumentViewSet(OrgScopedViewSet):
    modelo = KnowledgeDocument
    evento = "AI_KNOWLEDGE"
    serializer_class = KnowledgeDocumentSerializer
    permission_code_map = {**_mapa("ia:conocimiento:ver", "ia:conocimiento:gestionar"),
                           "reindexar": "ia:conocimiento:gestionar",
                           "buscar": "ia:conocimiento:ver"}

    def get_queryset(self):
        return super().get_queryset().annotate(fragmentos_count=Count("fragmentos"))

    def _indexar(self, doc):
        try:
            services.indexar_documento(doc, usuario=self.request.user)
        except AIError:
            pass  # el estado 'error' y el mensaje quedan en el documento

    def perform_create(self, serializer):
        doc = serializer.save(organizacion=self.request.user.organizacion,
                              creado_por=self.request.user)
        self._audit("CREATED", doc)
        self._indexar(doc)

    def perform_update(self, serializer):
        doc = serializer.save()
        self._audit("UPDATED", doc)
        if "contenido" in serializer.validated_data:
            self._indexar(doc)

    @extend_schema(request=None, responses=KnowledgeDocumentSerializer)
    @action(detail=True, methods=["post"])
    def reindexar(self, request, pk=None):
        doc = self.get_object()
        self._indexar(doc)
        doc.refresh_from_db()
        return Response(self.get_serializer(self.get_queryset().get(pk=doc.pk)).data)

    @extend_schema(request=BuscarConocimientoSerializer, responses={200: dict})
    @action(detail=False, methods=["post"])
    def buscar(self, request):
        s = BuscarConocimientoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            res = services.buscar_conocimiento(request.user.organizacion, s.validated_data["consulta"],
                                               s.validated_data["k"], usuario=request.user)
        except AIError as exc:
            return _error_ia(exc)
        return Response({"resultados": res})


def _salida(out) -> dict:
    return {
        "respuesta": out.resultado.texto, "proveedor": out.proveedor.nombre, "modelo": out.modelo,
        "tokens_entrada": out.resultado.tokens_in, "tokens_salida": out.resultado.tokens_out,
        "costo_usd": str(out.costo_usd), "mock": out.resultado.mock,
        "fallback_usado": out.fallback_usado,
    }


class SimuladorView(OrgScopedAPIView):
    permission_classes = [IsAuthenticated, require_permission("ia:proveedor:gestionar")]

    @extend_schema(request=SimuladorEntradaSerializer, responses=SimuladorSalidaSerializer)
    def post(self, request):
        s = SimuladorEntradaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        org = request.user.organizacion
        try:
            system = (services.render_prompt(org, d["prompt_clave"], **d.get("variables", {}))
                      if d.get("prompt_clave") else "")
            ruta = None
            if d.get("proveedor"):
                prov = AIProviderConfig.objects.filter(organizacion=org, pk=d["proveedor"]).first()
                if not prov or not d.get("modelo"):
                    return Response({"detail": "Proveedor o modelo no válido.", "errors": {}},
                                    status=400)
                ruta = AITaskRoute(organizacion=org, funcion=d["funcion"], proveedor=prov,
                                   modelo=d["modelo"])
            out = services.ejecutar(
                org, d["funcion"],
                lambda ad, m, r: ad.chat([{"role": "user", "content": d["mensaje"]}], m,
                                         system=system, temperatura=r.temperatura,
                                         max_tokens=r.max_tokens),
                usuario=request.user, ruta=ruta, clave="simulador",
            )
        except AIError as exc:
            return _error_ia(exc)
        return Response(_salida(out))


class _ArchivoView(OrgScopedAPIView):
    parser_classes = [MultiPartParser, FormParser]
    permission_classes = [IsAuthenticated, require_permission("ia:proveedor:gestionar")]

    def _leer(self, request):
        s = ArchivoIASerializer(data=request.data)
        s.is_valid(raise_exception=True)
        f = s.validated_data["archivo"]
        if f.size > MAX_ARCHIVO:
            return None, Response({"detail": "El archivo supera 25 MB.", "errors": {}}, status=400)
        return f, None


class TranscribirView(_ArchivoView):
    @extend_schema(request=ArchivoIASerializer, responses=SimuladorSalidaSerializer)
    def post(self, request):
        f, err = self._leer(request)
        if err:
            return err
        try:
            out = services.transcribir(request.user.organizacion, f.read(), f.name,
                                       usuario=request.user)
        except AIError as exc:
            return _error_ia(exc)
        return Response(_salida(out))


class OcrView(_ArchivoView):
    @extend_schema(request=ArchivoIASerializer, responses=SimuladorSalidaSerializer)
    def post(self, request):
        f, err = self._leer(request)
        if err:
            return err
        mime = f.content_type or "image/png"
        if not mime.startswith("image/"):
            return Response({"detail": "El OCR solo acepta imágenes.", "errors": {}}, status=400)
        try:
            out = services.ocr(request.user.organizacion, f.read(), mime, usuario=request.user)
        except AIError as exc:
            return _error_ia(exc)
        return Response(_salida(out))


class ConsumoView(OrgScopedAPIView):
    permission_classes = [IsAuthenticated, require_permission("ia:proveedor:ver")]

    @extend_schema(responses={200: dict})
    def get(self, request):
        provs = AIProviderConfig.objects.filter(organizacion_id=self.get_organizacion_id())
        org_id = self.get_organizacion_id()
        mes = services._inicios()[1]
        por_funcion = (
            AIUsageLog.objects.filter(organizacion_id=org_id, creado_en__gte=mes)
            .values("funcion")
            .annotate(llamadas=Count("id"), errores=Count("id", filter=Q(exito=False)),
                      tokens=Sum("tokens_entrada") + Sum("tokens_salida"), costo=Sum("costo_usd"))
            .order_by("-costo", "funcion")
        )
        return Response({
            "proveedores": [services.estado_consumo(p) for p in provs],
            "por_funcion": [
                {"funcion": f["funcion"], "llamadas": f["llamadas"], "errores": f["errores"],
                 "tokens": f["tokens"] or 0, "costo_usd": str(f["costo"] or 0)}
                for f in por_funcion
            ],
        })


class FuncionesView(APIView):
    permission_classes = [IsAuthenticated, require_permission("ia:proveedor:ver")]

    @extend_schema(responses={200: dict})
    def get(self, request):
        return Response({
            "funciones": [{"clave": c, "nombre": n} for c, n in FUNCIONES_IA],
            "tipos_proveedor": [{"clave": c, "nombre": n} for c, n in AIProviderConfig.Tipo.choices],
        })


class AIReportViewSet(OrgScopedReadOnlyModelViewSet):
    """Reportes semanales de IA (solo lectura) + generación bajo demanda."""

    org_model = AIReport
    serializer_class = AIReportSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {"list": "reportes:tablero:ver", "retrieve": "reportes:tablero:ver",
                           "generar": "ia:reporte:generar"}

    def get_queryset(self):
        qs = super().get_queryset().select_related("canal")
        p = self.request.query_params
        if p.get("canal", "").isdigit():
            qs = qs.filter(canal_id=p["canal"])
        if p.get("alerta") == "true":
            qs = qs.filter(alerta_sentimiento=True)
        return qs

    @extend_schema(request=GenerarReporteSerializer, responses=AIReportSerializer)
    @action(detail=False, methods=["post"])
    def generar(self, request):
        s = GenerarReporteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        canal = get_object_or_404(
            Channel, pk=s.validated_data["canal"], organizacion_id=request.user.organizacion_id
        )
        desde, hasta = reports.semana_anterior()
        desde, hasta = s.validated_data.get("desde", desde), s.validated_data.get("hasta", hasta)
        if desde > hasta:
            return Response({"detail": "La fecha inicial no puede ser posterior a la final.",
                             "errors": {}}, status=400)
        reporte = reports.generar_reporte(canal, desde, hasta)
        return Response(AIReportSerializer(reporte).data)


class _ConversacionIAView(OrgScopedAPIView):
    """Base: conversación visible para el asesor (misma regla que la bandeja) y permiso del copiloto."""

    permission_classes = [IsAuthenticated, require_permission("ia:copiloto:usar")]

    def conversacion(self, request, pk) -> Conversation:
        user = request.user
        qs = Conversation.objects.filter(organizacion_id=self.get_organizacion_id())
        if not user.has_perm_code("inbox:conversacion:ver_todas"):
            dept_ids = list(user.departamentos.values_list("id", flat=True))
            qs = qs.filter(
                Q(asignado_a=user)
                | (Q(asignado_a__isnull=True) & (Q(departamento_id__in=dept_ids) | Q(departamento__isnull=True)))
            )
        return get_object_or_404(qs.select_related("organizacion"), pk=pk)


class SugerirRespuestasView(_ConversacionIAView):
    @extend_schema(request=None, responses=SugerenciasSerializer)
    def post(self, request, pk):
        try:
            return Response(copiloto.sugerir_respuestas(self.conversacion(request, pk), request.user))
        except AIError as exc:
            return _error_ia(exc)


class ResumirConversacionView(_ConversacionIAView):
    @extend_schema(request=None, responses=ConversationSummarySerializer)
    def post(self, request, pk):
        try:
            res = copiloto.resumir_conversacion(self.conversacion(request, pk), request.user)
        except AIError as exc:
            return _error_ia(exc)
        return Response(ConversationSummarySerializer(res).data, status=status.HTTP_201_CREATED)
