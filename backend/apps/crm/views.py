from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from simple_history.utils import update_change_reason

from apps.contacts.validators import parse_flexible_date
from apps.core.audit import registrar_evento_seguridad
from apps.core.models import Department, User
from apps.core.permissions import HasPermissionCode
from apps.core.viewsets import OrgScopedModelViewSet
from apps.crm.models import (
    ActivityType,
    Board,
    BoardStage,
    Case,
    CaseActivity,
    CaseDerivation,
    CaseNote,
)
from apps.crm.serializers import (
    ActivityTypeSerializer,
    BoardSerializer,
    BoardStageSerializer,
    CalendarEventSerializer,
    CaseActivitySerializer,
    CaseDerivationSerializer,
    CaseNoteSerializer,
    CaseSerializer,
    ChatterItemSerializer,
    CompleteActivitySerializer,
    DeriveCaseSerializer,
    IndicadorTableroSerializer,
    KanbanBoardResponseSerializer,
    MoveStageSerializer,
    SemaphoreSummarySerializer,
    StageReorderSerializer,
)
from apps.crm.services import build_calendar_events, build_case_chatter, compute_case_semaphore


def _pending_activities_prefetch() -> Prefetch:
    return Prefetch(
        "actividades",
        queryset=CaseActivity.objects.filter(estado=CaseActivity.Estado.PENDIENTE)
        .select_related("tipo", "asignado_a")
        .order_by("fecha_vencimiento", "hora_vencimiento", "id"),
        to_attr="_prefetched_pending_activities",
    )


def _apply_case_filters(qs, params, user):
    tablero = params.get("tablero")
    if tablero:
        qs = qs.filter(tablero_id=tablero)
    etapa = params.get("etapa")
    if etapa:
        qs = qs.filter(etapa_id=etapa)
    departamento = params.get("departamento")
    if departamento:
        qs = qs.filter(departamento_id=departamento)
    asignado = params.get("asignado_a")
    if asignado == "me":
        qs = qs.filter(asignado_a=user)
    elif asignado == "sin_asignar":
        qs = qs.filter(asignado_a__isnull=True)
    elif asignado:
        qs = qs.filter(asignado_a_id=asignado)
    contacto = params.get("contacto")
    if contacto:
        qs = qs.filter(contacto_id=contacto)
    org_aliada = params.get("organizacion_aliada")
    if org_aliada:
        qs = qs.filter(organizacion_aliada_id=org_aliada)
    prioridad = params.get("prioridad", "").strip()
    if prioridad:
        qs = qs.filter(prioridad=prioridad)
    etiqueta = params.get("etiqueta")
    if etiqueta:
        qs = qs.filter(etiquetas__id=etiqueta)
    abierto = params.get("abierto")
    if abierto == "true":
        qs = qs.filter(cerrado_en__isnull=True)
    elif abierto == "false":
        qs = qs.filter(cerrado_en__isnull=False)
    search = params.get("search", "").strip()
    if search:
        qs = qs.filter(
            Q(codigo__icontains=search)
            | Q(titulo__icontains=search)
            | Q(descripcion__icontains=search)
            | Q(contacto__nombre_completo__icontains=search)
            | Q(organizacion_aliada__nombre__icontains=search)
        )
    return qs.distinct()


class BoardViewSet(OrgScopedModelViewSet):
    org_model = Board
    serializer_class = BoardSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "seguimiento:caso:ver",
        "retrieve": "seguimiento:caso:ver",
        "kanban": "seguimiento:caso:ver",
        "indicadores": "seguimiento:caso:ver",
        "create": "seguimiento:caso:editar",
        "update": "seguimiento:caso:editar",
        "partial_update": "seguimiento:caso:editar",
        "reordenar_etapas": "seguimiento:caso:editar",
        "destroy": "seguimiento:caso:eliminar",
    }

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .select_related("departamento_responsable")
            .prefetch_related("etapas")
            .annotate(casos_count=Count("casos", distinct=True))
        )
        activo = self.request.query_params.get("activo")
        if activo in ("true", "false"):
            qs = qs.filter(activo=(activo == "true"))
        return qs.order_by("-es_predeterminado", "nombre", "id")

    def destroy(self, request, *args, **kwargs):
        board = self.get_object()
        if board.casos.exists():
            return Response(
                {"detail": "No puedes eliminar un tablero que tiene casos asociados."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)

    @extend_schema(responses=BoardStageSerializer(many=True), tags=["CRM - Tableros"])
    @action(detail=True, methods=["post"], url_path="reordenar-etapas")
    def reordenar_etapas(self, request, pk=None):
        board = self.get_object()
        serializer = StageReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        etapas_ids = serializer.validated_data["etapas_ids"]

        stages = {s.id: s for s in board.etapas.all()}
        invalid = [eid for eid in etapas_ids if eid not in stages]
        if invalid:
            return Response(
                {"detail": f"Etapas inválidas para este tablero: {invalid}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            for idx, eid in enumerate(etapas_ids):
                stage = stages[eid]
                stage.orden = idx
                stage.save(update_fields=["orden", "actualizado_en"])
        ordered = board.etapas.order_by("orden", "id")
        return Response(BoardStageSerializer(ordered, many=True).data)

    @extend_schema(responses=IndicadorTableroSerializer(many=True), tags=["CRM - Tableros"])
    @action(detail=False, methods=["get"], pagination_class=None)
    def indicadores(self, request):
        """Conteo de casos por tablero y etapa, con semáforo de actividades pendientes."""
        org_id = request.user.organizacion_id
        hoy = timezone.localdate()
        boards = (
            Board.objects.filter(organizacion_id=org_id, activo=True)
            .prefetch_related("etapas")
            .order_by("-es_predeterminado", "nombre", "id")
        )
        conteo_etapas = {
            row["etapa_id"]: row["n"]
            for row in Case.objects.filter(organizacion_id=org_id)
            .values("etapa_id")
            .annotate(n=Count("id"))
        }
        pendientes = CaseActivity.objects.filter(
            organizacion_id=org_id, estado=CaseActivity.Estado.PENDIENTE
        )
        resultado = []
        for board in boards:
            etapas = sorted((e for e in board.etapas.all() if e.activo), key=lambda e: (e.orden, e.id))
            filas = [
                {
                    "id": e.id,
                    "nombre": e.nombre,
                    "color": e.color,
                    "orden": e.orden,
                    "es_cierre_exitoso": e.es_cierre_exitoso,
                    "es_cierre_descartado": e.es_cierre_descartado,
                    "cantidad": conteo_etapas.get(e.id, 0),
                }
                for e in etapas
            ]
            casos = Case.objects.filter(organizacion_id=org_id, tablero=board)
            abiertos = casos.filter(
                etapa__es_cierre_exitoso=False, etapa__es_cierre_descartado=False
            )
            acts = pendientes.filter(caso__tablero=board)
            resultado.append(
                {
                    "id": board.id,
                    "nombre": board.nombre,
                    "color": board.color,
                    "total_casos": casos.count(),
                    "abiertos": abiertos.count(),
                    "cerrados_exitosos": casos.filter(etapa__es_cierre_exitoso=True).count(),
                    "cerrados_descartados": casos.filter(etapa__es_cierre_descartado=True).count(),
                    "actividades_vencidas": acts.filter(fecha_vencimiento__lt=hoy).count(),
                    "actividades_hoy": acts.filter(fecha_vencimiento=hoy).count(),
                    "actividades_futuras": acts.filter(fecha_vencimiento__gt=hoy).count(),
                    "casos_sin_actividad": abiertos.exclude(
                        actividades__estado=CaseActivity.Estado.PENDIENTE
                    ).count(),
                    "etapas": filas,
                }
            )
        return Response(IndicadorTableroSerializer(resultado, many=True).data)

    @extend_schema(responses=KanbanBoardResponseSerializer, tags=["CRM - Tableros"])
    @action(detail=True, methods=["get"])
    def kanban(self, request, pk=None):
        board = self.get_object()
        stages = list(board.etapas.filter(activo=True).order_by("orden", "id"))

        qs = (
            Case.objects.filter(organizacion_id=request.user.organizacion_id, tablero=board)
            .select_related(
                "tablero",
                "etapa",
                "contacto",
                "organizacion_aliada",
                "departamento",
                "asignado_a",
            )
            .prefetch_related("etiquetas", _pending_activities_prefetch())
        )
        qs = _apply_case_filters(qs, request.query_params, request.user).order_by(
            "posicion", "-actualizado_en", "-id"
        )

        semaforo_filter = request.query_params.get("semaforo", "").strip()
        hoy = timezone.localdate()

        cases_by_stage: dict[int, list[Case]] = {s.id: [] for s in stages}
        for case in qs:
            sem, _ = compute_case_semaphore(case, hoy=hoy)
            if semaforo_filter and sem != semaforo_filter:
                continue
            if case.etapa_id in cases_by_stage:
                cases_by_stage[case.etapa_id].append(case)

        columnas = []
        for stage in stages:
            stage_cases = cases_by_stage.get(stage.id, [])
            columnas.append(
                {
                    "etapa": BoardStageSerializer(stage).data,
                    "total_casos": len(stage_cases),
                    "casos": CaseSerializer(
                        stage_cases, many=True, context={"request": request}
                    ).data,
                }
            )

        return Response(
            {
                "tablero": BoardSerializer(board, context={"request": request}).data,
                "columnas": columnas,
            }
        )


class BoardStageViewSet(OrgScopedModelViewSet):
    org_model = BoardStage
    org_lookup = "tablero__organizacion_id"
    org_auto_assign = False
    serializer_class = BoardStageSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "seguimiento:caso:ver",
        "retrieve": "seguimiento:caso:ver",
        "create": "seguimiento:caso:editar",
        "update": "seguimiento:caso:editar",
        "partial_update": "seguimiento:caso:editar",
        "destroy": "seguimiento:caso:eliminar",
    }

    def get_queryset(self):
        qs = super().get_queryset().annotate(casos_count=Count("casos"))
        tablero = self.request.query_params.get("tablero")
        if tablero:
            qs = qs.filter(tablero_id=tablero)
        return qs.order_by("orden", "id")

    def destroy(self, request, *args, **kwargs):
        stage = self.get_object()
        if stage.casos.exists():
            return Response(
                {"detail": "Mueve los casos de esta etapa antes de eliminarla."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)


class ActivityTypeViewSet(OrgScopedModelViewSet):
    org_model = ActivityType
    serializer_class = ActivityTypeSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "seguimiento:caso:ver",
        "retrieve": "seguimiento:caso:ver",
        "create": "seguimiento:caso:editar",
        "update": "seguimiento:caso:editar",
        "partial_update": "seguimiento:caso:editar",
        "destroy": "seguimiento:caso:eliminar",
    }

    def get_queryset(self):
        qs = super().get_queryset()
        activo = self.request.query_params.get("activo")
        if activo in ("true", "false"):
            qs = qs.filter(activo=(activo == "true"))
        return qs.order_by("orden", "nombre", "id")


class CaseViewSet(OrgScopedModelViewSet):
    org_model = Case
    serializer_class = CaseSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "seguimiento:caso:ver",
        "retrieve": "seguimiento:caso:ver",
        "calendario": "seguimiento:caso:ver",
        "chatter": "seguimiento:caso:ver",
        "derivaciones": "seguimiento:caso:ver",
        "create": "seguimiento:caso:crear",
        "update": "seguimiento:caso:editar",
        "partial_update": "seguimiento:caso:editar",
        "mover_etapa": "seguimiento:caso:editar",
        "derivar": "seguimiento:caso:editar",
        "notas": "seguimiento:caso:editar",
        "actividades": "seguimiento:caso:editar",
        "destroy": "seguimiento:caso:eliminar",
    }

    def get_permissions(self):
        # GET en /notas/ o /actividades/ solo requiere ver
        if self.action in ("notas", "actividades") and self.request.method in ("GET", "HEAD", "OPTIONS"):
            self.permission_code_map = {
                **self.permission_code_map,
                self.action: "seguimiento:caso:ver",
            }
        return super().get_permissions()

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .select_related(
                "tablero",
                "etapa",
                "contacto",
                "organizacion_aliada",
                "departamento",
                "asignado_a",
                "creado_por",
            )
            .prefetch_related("etiquetas", _pending_activities_prefetch())
        )
        qs = _apply_case_filters(qs, self.request.query_params, self.request.user)

        semaforo_param = self.request.query_params.get("semaforo", "").strip()
        if semaforo_param:
            hoy = timezone.localdate()
            if semaforo_param == "vencida":
                qs = qs.filter(
                    actividades__estado=CaseActivity.Estado.PENDIENTE,
                    actividades__fecha_vencimiento__lt=hoy,
                ).distinct()
            elif semaforo_param == "hoy":
                qs = qs.filter(
                    actividades__estado=CaseActivity.Estado.PENDIENTE,
                    actividades__fecha_vencimiento=hoy,
                ).exclude(
                    actividades__estado=CaseActivity.Estado.PENDIENTE,
                    actividades__fecha_vencimiento__lt=hoy,
                ).distinct()
            elif semaforo_param == "futura":
                qs = qs.filter(
                    actividades__estado=CaseActivity.Estado.PENDIENTE,
                    actividades__fecha_vencimiento__gt=hoy,
                ).exclude(
                    actividades__estado=CaseActivity.Estado.PENDIENTE,
                    actividades__fecha_vencimiento__lte=hoy,
                ).distinct()
            elif semaforo_param == "sin_actividades":
                qs = qs.exclude(actividades__estado=CaseActivity.Estado.PENDIENTE)

        ordering = self.request.query_params.get("ordering", "").strip()
        allowed_orderings = {
            "creado_en",
            "-creado_en",
            "actualizado_en",
            "-actualizado_en",
            "fecha_limite",
            "-fecha_limite",
            "posicion",
            "prioridad",
        }
        if ordering in allowed_orderings:
            qs = qs.order_by(ordering, "-id")
        return qs

    def perform_create(self, serializer):
        case = serializer.save(
            organizacion=self.request.user.organizacion,
            creado_por=self.request.user,
        )
        update_change_reason(case, f"Caso creado en etapa {case.etapa.nombre}")
        registrar_evento_seguridad(
            self.request,
            evento="CASE_CREATED",
            detalle={"caso_id": case.id, "codigo": case.codigo, "tablero": case.tablero.nombre},
        )

    @extend_schema(request=MoveStageSerializer, responses=CaseSerializer, tags=["CRM - Casos"])
    @action(detail=True, methods=["post"], url_path="mover-etapa")
    def mover_etapa(self, request, pk=None):
        case = self.get_object()
        serializer = MoveStageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        target_board = case.tablero
        if data.get("tablero_id") and data["tablero_id"] != case.tablero_id:
            target_board = Board.objects.filter(
                id=data["tablero_id"], organizacion_id=request.user.organizacion_id
            ).first()
            if not target_board:
                raise ValidationError({"tablero_id": ["El tablero destino no existe."]})

        new_stage = BoardStage.objects.filter(
            id=data["etapa_id"], tablero=target_board, activo=True
        ).first()
        if not new_stage:
            raise ValidationError(
                {"etapa_id": ["La etapa destino no pertenece al tablero o está inactiva."]}
            )

        old_stage_name = case.etapa.nombre
        case.tablero = target_board
        case.etapa = new_stage
        if "posicion" in data:
            case.posicion = data["posicion"]
        case.save()
        update_change_reason(case, f"Etapa movida de '{old_stage_name}' a '{new_stage.nombre}'")

        if data.get("nota"):
            CaseNote.objects.create(
                organizacion=case.organizacion,
                caso=case,
                autor=request.user,
                tipo=CaseNote.Tipo.NOTA,
                cuerpo=data["nota"],
            )

        registrar_evento_seguridad(
            request,
            evento="CASE_STAGE_CHANGED",
            detalle={
                "caso_id": case.id,
                "codigo": case.codigo,
                "etapa_anterior": old_stage_name,
                "etapa_nueva": new_stage.nombre,
            },
        )
        refreshed = self.get_queryset().get(pk=case.pk)
        return Response(CaseSerializer(refreshed, context={"request": request}).data)

    @extend_schema(request=DeriveCaseSerializer, responses=CaseDerivationSerializer, tags=["CRM - Casos"])
    @action(detail=True, methods=["post"])
    def derivar(self, request, pk=None):
        case = self.get_object()
        serializer = DeriveCaseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        dest_dep = Department.objects.filter(
            id=data["departamento_destino"],
            organizacion_id=request.user.organizacion_id,
            activo=True,
        ).first()
        if not dest_dep:
            raise ValidationError(
                {"departamento_destino": ["El área destino no existe o está inactiva."]}
            )

        dest_user = None
        if data.get("usuario_destino"):
            dest_user = User.objects.filter(
                id=data["usuario_destino"],
                organizacion_id=request.user.organizacion_id,
                is_active=True,
            ).first()
            if not dest_user:
                raise ValidationError(
                    {"usuario_destino": ["El usuario destino no existe o está inactivo."]}
                )

        with transaction.atomic():
            orig_dep = case.departamento
            orig_user = case.asignado_a
            deriv = CaseDerivation.objects.create(
                organizacion=case.organizacion,
                caso=case,
                departamento_origen=orig_dep,
                departamento_destino=dest_dep,
                usuario_origen=orig_user,
                usuario_destino=dest_user,
                derivado_por=request.user,
                motivo=data["motivo"],
            )
            case.departamento = dest_dep
            if dest_user is not None:
                case.asignado_a = dest_user
            elif not data.get("mantener_asignado", False):
                case.asignado_a = None
            case.save()
            update_change_reason(case, f"Caso derivado a {dest_dep.nombre}")

            orig_name = orig_dep.nombre if orig_dep else "Sin área"
            dest_user_txt = (
                f" (asignado a {dest_user.nombre_completo or dest_user.email})"
                if dest_user
                else ""
            )
            CaseNote.objects.create(
                organizacion=case.organizacion,
                caso=case,
                autor=request.user,
                tipo=CaseNote.Tipo.SISTEMA,
                cuerpo=f"Derivado de {orig_name} a {dest_dep.nombre}{dest_user_txt}. Motivo: {data['motivo']}",
            )
            registrar_evento_seguridad(
                request,
                evento="CASE_DERIVED",
                detalle={
                    "caso_id": case.id,
                    "codigo": case.codigo,
                    "departamento_origen": orig_name,
                    "departamento_destino": dest_dep.nombre,
                },
            )

        return Response(CaseDerivationSerializer(deriv).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=CaseDerivationSerializer(many=True), tags=["CRM - Casos"])
    @action(detail=True, methods=["get"])
    def derivaciones(self, request, pk=None):
        case = self.get_object()
        qs = case.derivaciones.select_related(
            "departamento_origen",
            "departamento_destino",
            "usuario_destino",
            "derivado_por",
        )
        return Response(CaseDerivationSerializer(qs, many=True).data)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="categoria",
                type=str,
                enum=["todo", "nota", "cambio", "derivacion", "actividad"],
                default="todo",
            )
        ],
        responses=ChatterItemSerializer(many=True),
        tags=["CRM - Chatter"],
    )
    @action(detail=True, methods=["get"])
    def chatter(self, request, pk=None):
        case = self.get_object()
        categoria = request.query_params.get("categoria", "todo").strip()
        timeline = build_case_chatter(case, categoria=categoria)
        return Response(ChatterItemSerializer(timeline, many=True).data)

    @extend_schema(request=CaseNoteSerializer, responses=CaseNoteSerializer(many=True), tags=["CRM - Chatter"])
    @action(detail=True, methods=["get", "post"])
    def notas(self, request, pk=None):
        case = self.get_object()
        if request.method == "GET":
            qs = case.notas_chatter.select_related("autor").prefetch_related("menciones")
            return Response(CaseNoteSerializer(qs, many=True).data)

        payload = {**request.data, "caso": case.id}
        serializer = CaseNoteSerializer(data=payload, context={"request": request})
        serializer.is_valid(raise_exception=True)
        note = serializer.save(organizacion=case.organizacion, autor=request.user)
        return Response(CaseNoteSerializer(note).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=CaseActivitySerializer,
        responses=CaseActivitySerializer(many=True),
        tags=["CRM - Actividades"],
    )
    @action(detail=True, methods=["get", "post"])
    def actividades(self, request, pk=None):
        case = self.get_object()
        if request.method == "GET":
            qs = case.actividades.select_related("tipo", "asignado_a", "caso")
            return Response(CaseActivitySerializer(qs, many=True).data)

        payload = {**request.data, "caso": case.id}
        serializer = CaseActivitySerializer(data=payload, context={"request": request})
        serializer.is_valid(raise_exception=True)
        activity = serializer.save(
            organizacion=case.organizacion,
            creado_por=request.user,
            asignado_a=serializer.validated_data.get("asignado_a") or case.asignado_a or request.user,
        )
        return Response(CaseActivitySerializer(activity).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[
            OpenApiParameter(name="desde", type=str, description="Fecha inicio (YYYY-MM-DD o dd/mm/yyyy)"),
            OpenApiParameter(name="hasta", type=str, description="Fecha fin (YYYY-MM-DD o dd/mm/yyyy)"),
            OpenApiParameter(name="tablero", type=int),
            OpenApiParameter(name="departamento", type=int),
            OpenApiParameter(name="asignado_a", type=str),
        ],
        responses=CalendarEventSerializer(many=True),
        tags=["CRM - Calendario"],
    )
    @action(detail=False, methods=["get"])
    def calendario(self, request):
        asignado_param = request.query_params.get("asignado_a")
        asignado_id = None
        if asignado_param == "me":
            asignado_id = request.user.id
        elif asignado_param:
            try:
                asignado_id = int(asignado_param)
            except ValueError:
                raise ValidationError({"asignado_a": ["ID de usuario inválido."]}) from None

        try:
            events = build_calendar_events(
                request.user.organizacion_id,
                desde_raw=request.query_params.get("desde"),
                hasta_raw=request.query_params.get("hasta"),
                tablero_id=request.query_params.get("tablero"),
                departamento_id=request.query_params.get("departamento"),
                asignado_a_id=asignado_id,
            )
        except ValueError as exc:
            raise ValidationError({"fecha": [str(exc)]}) from None
        return Response(events)


class CaseActivityViewSet(OrgScopedModelViewSet):
    org_model = CaseActivity
    serializer_class = CaseActivitySerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "seguimiento:caso:ver",
        "retrieve": "seguimiento:caso:ver",
        "resumen_semaforo": "seguimiento:caso:ver",
        "create": "seguimiento:caso:editar",
        "update": "seguimiento:caso:editar",
        "partial_update": "seguimiento:caso:editar",
        "completar": "seguimiento:caso:editar",
        "cancelar": "seguimiento:caso:editar",
        "destroy": "seguimiento:caso:eliminar",
    }

    def get_queryset(self):
        qs = super().get_queryset().select_related(
            "caso", "tipo", "asignado_a", "creado_por", "completada_por"
        )

        caso = self.request.query_params.get("caso")
        if caso:
            qs = qs.filter(caso_id=caso)
        tablero = self.request.query_params.get("tablero")
        if tablero:
            qs = qs.filter(caso__tablero_id=tablero)
        asignado = self.request.query_params.get("asignado_a")
        if asignado == "me":
            qs = qs.filter(asignado_a=self.request.user)
        elif asignado:
            qs = qs.filter(asignado_a_id=asignado)
        estado = self.request.query_params.get("estado", "").strip()
        if estado:
            qs = qs.filter(estado=estado)

        semaforo = self.request.query_params.get("semaforo", "").strip()
        hoy = timezone.localdate()
        if semaforo == "vencida":
            qs = qs.filter(estado=CaseActivity.Estado.PENDIENTE, fecha_vencimiento__lt=hoy)
        elif semaforo == "hoy":
            qs = qs.filter(estado=CaseActivity.Estado.PENDIENTE, fecha_vencimiento=hoy)
        elif semaforo == "futura":
            qs = qs.filter(estado=CaseActivity.Estado.PENDIENTE, fecha_vencimiento__gt=hoy)

        desde = self.request.query_params.get("desde")
        hasta = self.request.query_params.get("hasta")
        if desde:
            try:
                qs = qs.filter(fecha_vencimiento__gte=parse_flexible_date(desde))
            except ValueError as exc:
                raise ValidationError({"desde": [str(exc)]}) from None
        if hasta:
            try:
                qs = qs.filter(fecha_vencimiento__lte=parse_flexible_date(hasta))
            except ValueError as exc:
                raise ValidationError({"hasta": [str(exc)]}) from None
        return qs

    def perform_create(self, serializer):
        caso = serializer.validated_data["caso"]
        serializer.save(
            organizacion=self.request.user.organizacion,
            creado_por=self.request.user,
            asignado_a=serializer.validated_data.get("asignado_a")
            or caso.asignado_a
            or self.request.user,
        )

    @extend_schema(responses=SemaphoreSummarySerializer, tags=["CRM - Actividades"])
    @action(detail=False, methods=["get"], url_path="resumen-semaforo")
    def resumen_semaforo(self, request):
        qs = CaseActivity.objects.filter(
            organizacion_id=request.user.organizacion_id,
            estado=CaseActivity.Estado.PENDIENTE,
        )
        if request.query_params.get("asignado_a") == "me":
            qs = qs.filter(asignado_a=request.user)
        elif request.query_params.get("asignado_a"):
            qs = qs.filter(asignado_a_id=request.query_params.get("asignado_a"))
        if request.query_params.get("tablero"):
            qs = qs.filter(caso__tablero_id=request.query_params.get("tablero"))
        if request.query_params.get("departamento"):
            qs = qs.filter(caso__departamento_id=request.query_params.get("departamento"))

        hoy = timezone.localdate()
        vencidas = qs.filter(fecha_vencimiento__lt=hoy).count()
        hoy_count = qs.filter(fecha_vencimiento=hoy).count()
        futuras = qs.filter(fecha_vencimiento__gt=hoy).count()
        return Response(
            {
                "vencidas": vencidas,
                "hoy": hoy_count,
                "futuras": futuras,
                "total_pendientes": vencidas + hoy_count + futuras,
            }
        )

    @extend_schema(
        request=CompleteActivitySerializer,
        responses=CaseActivitySerializer,
        tags=["CRM - Actividades"],
    )
    @action(detail=True, methods=["post"])
    def completar(self, request, pk=None):
        activity = self.get_object()
        if activity.estado != CaseActivity.Estado.PENDIENTE:
            return Response(
                {"detail": "Solo se pueden completar actividades pendientes."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = CompleteActivitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        resultado = serializer.validated_data["resultado"]

        with transaction.atomic():
            activity.estado = CaseActivity.Estado.COMPLETADA
            activity.completada_en = timezone.now()
            activity.completada_por = request.user
            activity.resultado = resultado
            activity.save(
                update_fields=[
                    "estado",
                    "completada_en",
                    "completada_por",
                    "resultado",
                    "actualizado_en",
                ]
            )
            CaseNote.objects.create(
                organizacion=activity.organizacion,
                caso=activity.caso,
                autor=request.user,
                tipo=CaseNote.Tipo.SISTEMA,
                cuerpo=f"Actividad completada ({activity.tipo.nombre}): {activity.resumen}"
                + (f". Resultado: {resultado}" if resultado else ""),
            )
        return Response(CaseActivitySerializer(activity).data)

    @extend_schema(request=None, responses=CaseActivitySerializer, tags=["CRM - Actividades"])
    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        activity = self.get_object()
        if activity.estado != CaseActivity.Estado.PENDIENTE:
            return Response(
                {"detail": "Solo se pueden cancelar actividades pendientes."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        activity.estado = CaseActivity.Estado.CANCELADA
        activity.save(update_fields=["estado", "actualizado_en"])
        return Response(CaseActivitySerializer(activity).data)


class CaseNoteViewSet(OrgScopedModelViewSet):
    org_model = CaseNote
    serializer_class = CaseNoteSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "seguimiento:caso:ver",
        "retrieve": "seguimiento:caso:ver",
        "create": "seguimiento:caso:editar",
        "update": "seguimiento:caso:editar",
        "partial_update": "seguimiento:caso:editar",
        "destroy": "seguimiento:caso:eliminar",
    }

    def get_queryset(self):
        qs = super().get_queryset().select_related("autor", "caso").prefetch_related("menciones")
        caso = self.request.query_params.get("caso")
        if caso:
            qs = qs.filter(caso_id=caso)
        return qs

    def perform_create(self, serializer):
        serializer.save(organizacion=self.get_organizacion(), autor=self.request.user)
