from datetime import timedelta

from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.contacts.duplicados import detectar_duplicados, fusionar_contactos, linea_de_tiempo
from apps.contacts.habeas_services import (
    approve_habeas_request,
    cancel_habeas_request,
    execute_habeas_request,
    reject_habeas_request,
    render_contact_habeas_export,
)
from apps.contacts.models import (
    AlliedOrganization,
    Contact,
    ContactTag,
    CustomFieldDefinition,
    HabeasDataRecord,
    HabeasDataRequest,
)
from apps.contacts.serializers import (
    AlliedOrganizationSerializer,
    Contact360Serializer,
    ContactImportResultSerializer,
    ContactImportSerializer,
    ContactMergeSerializer,
    ContactSerializer,
    ContactTagSerializer,
    ContactTimelineEventSerializer,
    CustomFieldDefinitionSerializer,
    DuplicateGroupSerializer,
    HabeasDataRecordSerializer,
    HabeasDataRequestDecisionSerializer,
    HabeasDataRequestExecuteSerializer,
    HabeasDataRequestRejectSerializer,
    HabeasDataRequestSerializer,
    HabeasDataRequestSummarySerializer,
    HabeasDataUpdateSerializer,
)
from apps.contacts.services import (
    export_contacts,
    export_import_template,
    import_contacts_file,
)
from apps.core.audit import obtener_ip_cliente, registrar_evento_seguridad
from apps.core.permissions import HasPermissionCode
from apps.core.viewsets import OrgScopedModelViewSet


def _compute_contact_360_crm_data(contact: Contact) -> tuple[list[dict], list[dict], dict]:
    """Obtiene casos y actividades próximas del contacto sin acoplar migraciones."""
    try:
        from apps.crm.models import Case, CaseActivity
    except Exception:
        return [], [], {
            "total_casos": 0,
            "casos_abiertos": 0,
            "actividades_vencidas": 0,
            "actividades_hoy": 0,
            "actividades_futuras": 0,
        }

    casos_qs = (
        Case.objects.filter(organizacion_id=contact.organizacion_id, contacto=contact)
        .select_related("tablero", "etapa", "departamento", "asignado_a")
        .order_by("-actualizado_en")
    )
    casos_data = []
    for c in casos_qs[:50]:
        casos_data.append(
            {
                "id": c.id,
                "codigo": c.codigo,
                "titulo": c.titulo,
                "tablero": c.tablero.nombre,
                "etapa": c.etapa.nombre,
                "etapa_color": c.etapa.color,
                "prioridad": c.prioridad,
                "departamento": c.departamento.nombre if c.departamento_id else None,
                "asignado_a": (
                    c.asignado_a.nombre_completo or c.asignado_a.email
                    if c.asignado_a_id
                    else None
                ),
                "cerrado_en": c.cerrado_en,
                "actualizado_en": c.actualizado_en,
            }
        )

    act_qs = (
        CaseActivity.objects.filter(
            organizacion_id=contact.organizacion_id,
            caso__contacto=contact,
            estado=CaseActivity.Estado.PENDIENTE,
        )
        .select_related("caso", "tipo", "asignado_a")
        .order_by("fecha_vencimiento", "hora_vencimiento")
    )
    hoy = timezone.localdate()
    vencidas = hoy_count = futuras = 0
    actividades_data = []
    for act in act_qs[:50]:
        if act.fecha_vencimiento < hoy:
            semaforo = "vencida"
            vencidas += 1
        elif act.fecha_vencimiento == hoy:
            semaforo = "hoy"
            hoy_count += 1
        else:
            semaforo = "futura"
            futuras += 1
        actividades_data.append(
            {
                "id": act.id,
                "caso_id": act.caso_id,
                "caso_codigo": act.caso.codigo,
                "tipo": act.tipo.nombre,
                "resumen": act.resumen,
                "fecha_vencimiento": act.fecha_vencimiento.isoformat(),
                "hora_vencimiento": (
                    act.hora_vencimiento.strftime("%H:%M") if act.hora_vencimiento else None
                ),
                "semaforo": semaforo,
                "asignado_a": (
                    act.asignado_a.nombre_completo or act.asignado_a.email
                    if act.asignado_a_id
                    else None
                ),
            }
        )

    total_casos = casos_qs.count()
    casos_abiertos = casos_qs.filter(cerrado_en__isnull=True).count()
    return casos_data, actividades_data, {
        "total_casos": total_casos,
        "casos_abiertos": casos_abiertos,
        "actividades_vencidas": vencidas,
        "actividades_hoy": hoy_count,
        "actividades_futuras": futuras,
    }


class AlliedOrganizationViewSet(OrgScopedModelViewSet):
    org_model = AlliedOrganization
    serializer_class = AlliedOrganizationSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "contactos:contacto:ver",
        "retrieve": "contactos:contacto:ver",
        "create": "contactos:contacto:crear",
        "update": "contactos:contacto:editar",
        "partial_update": "contactos:contacto:editar",
        "destroy": "contactos:contacto:eliminar",
    }

    def get_queryset(self):
        qs = super().get_queryset().annotate(
            contactos_count=Count("contactos", filter=Q(contactos__activo=True))
        )

        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(nombre__icontains=search)
                | Q(siglas__icontains=search)
                | Q(sector__icontains=search)
                | Q(ciudad__icontains=search)
            )
        tipo = self.request.query_params.get("tipo", "").strip()
        if tipo:
            qs = qs.filter(tipo=tipo)
        activo = self.request.query_params.get("activo")
        if activo in ("true", "false"):
            qs = qs.filter(activo=(activo == "true"))
        return qs.order_by("nombre", "id")


class ContactTagViewSet(OrgScopedModelViewSet):
    org_model = ContactTag
    serializer_class = ContactTagSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "contactos:contacto:ver",
        "retrieve": "contactos:contacto:ver",
        "create": "contactos:contacto:crear",
        "update": "contactos:contacto:editar",
        "partial_update": "contactos:contacto:editar",
        "destroy": "contactos:contacto:eliminar",
    }

    def get_queryset(self):
        qs = super().get_queryset().annotate(
            contactos_count=Count("contactos", filter=Q(contactos__activo=True))
        )
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(nombre__icontains=search) | Q(descripcion__icontains=search))
        return qs.order_by("nombre", "id")


class CustomFieldDefinitionViewSet(OrgScopedModelViewSet):
    org_model = CustomFieldDefinition
    serializer_class = CustomFieldDefinitionSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "contactos:contacto:ver",
        "retrieve": "contactos:contacto:ver",
        "create": "contactos:contacto:editar",
        "update": "contactos:contacto:editar",
        "partial_update": "contactos:contacto:editar",
        "destroy": "contactos:contacto:eliminar",
    }

    def get_queryset(self):
        qs = super().get_queryset()
        entidad = self.request.query_params.get("entidad", "").strip()
        if entidad:
            qs = qs.filter(entidad=entidad)
        activo = self.request.query_params.get("activo")
        if activo in ("true", "false"):
            qs = qs.filter(activo=(activo == "true"))
        return qs.order_by("entidad", "orden", "id")


class ContactViewSet(OrgScopedModelViewSet):
    org_model = Contact
    serializer_class = ContactSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "contactos:contacto:ver",
        "retrieve": "contactos:contacto:ver",
        "vista_360": "contactos:contacto:ver",
        "linea_tiempo": "contactos:contacto:ver",
        "duplicados": "contactos:contacto:fusionar",
        "fusionar": "contactos:contacto:fusionar",
        "create": "contactos:contacto:crear",
        "update": "contactos:contacto:editar",
        "partial_update": "contactos:contacto:editar",
        "habeas_data": "contactos:contacto:editar",
        "restaurar": "contactos:contacto:editar",
        "destroy": "contactos:contacto:eliminar",
        "exportar": "contactos:contacto:exportar",
        "exportar_datos": "contactos:habeas_data:gestionar",
        "plantilla_importacion": "contactos:contacto:exportar",
        "importar": "contactos:contacto:exportar",
    }

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .select_related("organizacion_aliada", "propietario")
            .prefetch_related("etiquetas")
        )
        incluir_archivados = self.request.query_params.get("incluir_archivados") == "true"
        activo_param = self.request.query_params.get("activo")
        if self.action == "restaurar":
            return qs
        if activo_param in ("true", "false"):
            qs = qs.filter(activo=(activo_param == "true"))
        elif not incluir_archivados:
            qs = qs.filter(activo=True)

        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(nombre_completo__icontains=search)
                | Q(correo__icontains=search)
                | Q(telefono__icontains=search)
                | Q(whatsapp_id__icontains=search)
                | Q(instagram_handle__icontains=search)
                | Q(organizacion_aliada__nombre__icontains=search)
            )
        tag_id = self.request.query_params.get("etiqueta")
        if tag_id:
            qs = qs.filter(etiquetas__id=tag_id)
        hd = self.request.query_params.get("habeas_data_estado", "").strip()
        if hd:
            qs = qs.filter(habeas_data_estado=hd)
        org_aliada = self.request.query_params.get("organizacion_aliada")
        if org_aliada:
            qs = qs.filter(organizacion_aliada_id=org_aliada)
        propietario = self.request.query_params.get("propietario")
        if propietario == "me":
            qs = qs.filter(propietario=self.request.user)
        elif propietario:
            qs = qs.filter(propietario_id=propietario)
        return qs.distinct()

    def perform_create(self, serializer):
        contact = serializer.save(organizacion=self.request.user.organizacion)
        registrar_evento_seguridad(
            self.request,
            evento="CONTACT_CREATED",
            detalle={"contacto_id": contact.id, "nombre": contact.nombre_completo},
        )

    def destroy(self, request, *args, **kwargs):
        contact = self.get_object()
        contact.activo = False
        contact.save(update_fields=["activo", "actualizado_en"])
        registrar_evento_seguridad(
            request,
            evento="CONTACT_ARCHIVED",
            detalle={"contacto_id": contact.id, "nombre": contact.nombre_completo},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses=ContactSerializer, tags=["Contactos"])
    @action(detail=True, methods=["post"])
    def restaurar(self, request, pk=None):
        contact = self.get_object()
        contact.activo = True
        contact.save(update_fields=["activo", "actualizado_en"])
        registrar_evento_seguridad(
            request,
            evento="CONTACT_RESTORED",
            detalle={"contacto_id": contact.id, "nombre": contact.nombre_completo},
        )
        return Response(ContactSerializer(contact, context={"request": request}).data)

    @extend_schema(responses=Contact360Serializer, tags=["Contactos"])
    @action(detail=True, methods=["get"], url_path="360")
    def vista_360(self, request, pk=None):
        contact = self.get_object()
        defs = CustomFieldDefinition.objects.filter(
            organizacion_id=contact.organizacion_id,
            entidad=CustomFieldDefinition.Entidad.CONTACTO,
            activo=True,
        )
        hd_records = contact.historial_habeas_data.select_related("registrado_por")[:50]
        hd_requests = contact.solicitudes_habeas_data.select_related(
            "solicitado_por", "aprobado_por", "ejecutado_por"
        )[:25]
        casos, actividades, metricas = _compute_contact_360_crm_data(contact)
        history_entries = [
            {
                "history_id": h.history_id,
                "history_date": h.history_date,
                "history_type": h.history_type,
                "usuario": (
                    h.history_user.nombre_completo or h.history_user.email
                    if h.history_user_id
                    else None
                ),
                "nombre_completo": h.nombre_completo,
                "habeas_data_estado": h.habeas_data_estado,
                "razon": h.history_change_reason or "",
            }
            for h in contact.history.select_related("history_user").all()[:25]
        ]
        payload = {
            "contacto": ContactSerializer(contact, context={"request": request}).data,
            "definiciones_campos": CustomFieldDefinitionSerializer(defs, many=True).data,
            "historial_habeas_data": HabeasDataRecordSerializer(hd_records, many=True).data,
            "solicitudes_habeas_data": HabeasDataRequestSerializer(hd_requests, many=True).data,
            "casos": casos,
            "actividades_proximas": actividades,
            "historial_cambios": history_entries,
            "metricas": metricas,
            "resumenes_ia": [
                {"id": r.id, "conversacion_id": r.conversacion_id, "texto": r.texto,
                 "es_mock": r.es_mock, "creado_en": r.creado_en}
                for r in contact.resumenes_ia.all()[:10]
            ],
        }
        return Response(payload)

    @extend_schema(responses=ContactTimelineEventSerializer(many=True), tags=["Contactos"])
    @action(detail=True, methods=["get"], url_path="linea-tiempo", pagination_class=None)
    def linea_tiempo(self, request, pk=None):
        return Response(linea_de_tiempo(self.get_object()))

    @extend_schema(responses=DuplicateGroupSerializer(many=True), tags=["Contactos"])
    @action(detail=False, methods=["get"], pagination_class=None)
    def duplicados(self, request):
        grupos = detectar_duplicados(request.user.organizacion_id)
        return Response(DuplicateGroupSerializer(grupos, many=True, context={"request": request}).data)

    @extend_schema(request=ContactMergeSerializer, responses=ContactSerializer, tags=["Contactos"])
    @action(detail=False, methods=["post"])
    def fusionar(self, request):
        s = ContactMergeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        principal = get_object_or_404(self.get_queryset(), pk=s.validated_data["principal"])
        duplicados = list(self.get_queryset().filter(pk__in=s.validated_data["duplicados"]))
        if len(duplicados) != len(set(s.validated_data["duplicados"])):
            raise ValidationError({"duplicados": "Algún contacto no existe o está archivado."})
        fusionado = fusionar_contactos(principal, duplicados, request.user)
        registrar_evento_seguridad(
            request, evento="CONTACT_MERGED",
            detalle={"principal_id": principal.id, "duplicados_ids": [d.id for d in duplicados]},
        )
        return Response(ContactSerializer(fusionado, context={"request": request}).data)

    @extend_schema(
        request=HabeasDataUpdateSerializer,
        responses=HabeasDataRecordSerializer(many=True),
        tags=["Contactos - Habeas Data"],
    )
    @action(detail=True, methods=["get", "post"], url_path="habeas-data")
    def habeas_data(self, request, pk=None):
        contact = self.get_object()
        if request.method == "GET":
            records = contact.historial_habeas_data.select_related("registrado_por")
            return Response(HabeasDataRecordSerializer(records, many=True).data)

        serializer = HabeasDataUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        contact.habeas_data_estado = data["estado"]
        contact.habeas_data_fecha = timezone.now()
        contact.habeas_data_canal = data["canal"]
        contact.habeas_data_nota = data["evidencia"][:255]
        contact.save(
            update_fields=[
                "habeas_data_estado",
                "habeas_data_fecha",
                "habeas_data_canal",
                "habeas_data_nota",
                "actualizado_en",
            ]
        )

        record = HabeasDataRecord.objects.create(
            organizacion=contact.organizacion,
            contacto=contact,
            estado=data["estado"],
            canal=data["canal"],
            fuente=data["fuente"],
            evidencia=data["evidencia"],
            registrado_por=request.user,
            ip=obtener_ip_cliente(request),
        )
        registrar_evento_seguridad(
            request,
            evento="HABEAS_DATA_UPDATED",
            detalle={
                "contacto_id": contact.id,
                "estado": data["estado"],
                "canal": data["canal"],
            },
        )
        return Response(HabeasDataRecordSerializer(record).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="formato",
                type=str,
                enum=["xlsx", "csv"],
                default="xlsx",
                description="Formato de exportación (xlsx o csv).",
            )
        ],
        responses={(200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"): bytes},
        tags=["Contactos - Import/Export"],
    )
    @action(detail=False, methods=["get"])
    def exportar(self, request):
        formato = request.query_params.get("formato", "xlsx").lower()
        qs = self.get_queryset()
        content, content_type, filename = export_contacts(
            qs, request.user.organizacion_id, formato=formato
        )
        registrar_evento_seguridad(
            request,
            evento="CONTACTS_EXPORTED",
            detalle={"formato": formato, "total": qs.count()},
        )
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="formato",
                type=str,
                enum=["xlsx", "csv"],
                default="xlsx",
            )
        ],
        responses={(200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"): bytes},
        tags=["Contactos - Import/Export"],
    )
    @action(detail=False, methods=["get"], url_path="plantilla-importacion")
    def plantilla_importacion(self, request):
        formato = request.query_params.get("formato", "xlsx").lower()
        content, content_type, filename = export_import_template(
            request.user.organizacion_id, formato=formato
        )
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    @extend_schema(
        request=ContactImportSerializer,
        responses=ContactImportResultSerializer,
        tags=["Contactos - Import/Export"],
    )
    @action(
        detail=False,
        methods=["post"],
        parser_classes=[MultiPartParser, FormParser],
    )
    def importar(self, request):
        serializer = ContactImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = import_contacts_file(
            serializer.validated_data["archivo"],
            organizacion=request.user.organizacion,
            usuario=request.user,
            request=request,
            actualizar_existentes=serializer.validated_data["actualizar_existentes"],
        )
        registrar_evento_seguridad(
            request,
            evento="CONTACTS_IMPORTED",
            detalle={
                "creados": result["creados"],
                "actualizados": result["actualizados"],
                "omitidos": result["omitidos"],
                "errores_count": len(result["errores"]),
            },
        )
        return Response(result, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="formato",
                type=str,
                enum=["json", "csv"],
                default="json",
                description="Formato de exportación completa Habeas Data (json o csv).",
            )
        ],
        responses={(200, "application/json"): bytes, (200, "text/csv"): bytes},
        tags=["Contactos - Habeas Data"],
    )
    @action(detail=True, methods=["get"], url_path="exportar-datos")
    def exportar_datos(self, request, pk=None):
        contact = self.get_object()
        formato = request.query_params.get("formato", "json").lower()
        content, content_type, filename, resumen = render_contact_habeas_export(
            contact, formato=formato
        )
        registrar_evento_seguridad(
            request,
            evento="HABEAS_DATA_EXPORTED",
            detalle={"contacto_id": contact.id, "directo": True, **resumen},
        )
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class HabeasDataRequestViewSet(OrgScopedModelViewSet):
    """Bandeja y flujo completo de solicitudes ARCO / Habeas Data."""

    org_model = HabeasDataRequest
    serializer_class = HabeasDataRequestSerializer
    http_method_names = ["get", "post", "head", "options"]
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "contactos:habeas_data:ver",
        "retrieve": "contactos:habeas_data:ver",
        "resumen": "contactos:habeas_data:ver",
        "create": "contactos:habeas_data:gestionar",
        "aprobar": "contactos:habeas_data:gestionar",
        "rechazar": "contactos:habeas_data:gestionar",
        "cancelar": "contactos:habeas_data:gestionar",
        "ejecutar": "contactos:habeas_data:gestionar",
        "descargar": "contactos:habeas_data:gestionar",
    }

    def get_queryset(self):
        qs = super().get_queryset().select_related(
            "contacto", "solicitado_por", "aprobado_por", "ejecutado_por"
        )

        tipo = self.request.query_params.get("tipo", "").strip()
        if tipo:
            qs = qs.filter(tipo=tipo)
        estado = self.request.query_params.get("estado", "").strip()
        if estado:
            qs = qs.filter(estado=estado)
        contacto_id = self.request.query_params.get("contacto", "").strip()
        if contacto_id:
            qs = qs.filter(Q(contacto_id=contacto_id) | Q(contacto_id_snapshot=contacto_id))
        vencidas = self.request.query_params.get("vencidas")
        if vencidas == "true":
            hoy = timezone.localdate()
            qs = qs.filter(
                estado__in=[
                    HabeasDataRequest.Estado.PENDIENTE,
                    HabeasDataRequest.Estado.APROBADA,
                ],
                fecha_limite__lt=hoy,
            )
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(codigo__icontains=search)
                | Q(contacto_resumen__icontains=search)
                | Q(solicitante_nombre__icontains=search)
                | Q(motivo__icontains=search)
            )
        return qs.order_by("-creado_en", "-id")

    def perform_create(self, serializer):
        req = serializer.save(
            organizacion=self.request.user.organizacion,
            solicitado_por=self.request.user,
        )
        registrar_evento_seguridad(
            self.request,
            evento="HABEAS_DATA_REQUEST_CREATED",
            detalle={
                "solicitud_id": req.id,
                "codigo": req.codigo,
                "tipo": req.tipo,
                "contacto_id": req.contacto_id_snapshot,
                "fecha_limite": req.fecha_limite.isoformat(),
            },
        )

    @extend_schema(responses=HabeasDataRequestSummarySerializer, tags=["Contactos - Habeas Data"])
    @action(detail=False, methods=["get"])
    def resumen(self, request):
        base = HabeasDataRequest.objects.filter(organizacion_id=request.user.organizacion_id)
        hoy = timezone.localdate()
        en_tres_dias = hoy + timedelta(days=3)
        activos = base.filter(
            estado__in=[HabeasDataRequest.Estado.PENDIENTE, HabeasDataRequest.Estado.APROBADA]
        )
        payload = {
            "pendientes": base.filter(estado=HabeasDataRequest.Estado.PENDIENTE).count(),
            "aprobadas": base.filter(estado=HabeasDataRequest.Estado.APROBADA).count(),
            "completadas": base.filter(estado=HabeasDataRequest.Estado.COMPLETADA).count(),
            "rechazadas": base.filter(estado=HabeasDataRequest.Estado.RECHAZADA).count(),
            "canceladas": base.filter(estado=HabeasDataRequest.Estado.CANCELADA).count(),
            "vencidas": activos.filter(fecha_limite__lt=hoy).count(),
            "por_vencer": activos.filter(fecha_limite__gte=hoy, fecha_limite__lte=en_tres_dias).count(),
        }
        return Response(payload)

    @extend_schema(
        request=HabeasDataRequestDecisionSerializer,
        responses=HabeasDataRequestSerializer,
        tags=["Contactos - Habeas Data"],
    )
    @action(detail=True, methods=["post"])
    def aprobar(self, request, pk=None):
        req = self.get_object()
        serializer = HabeasDataRequestDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        approve_habeas_request(
            req,
            user=request.user,
            decision_nota=serializer.validated_data.get("decision_nota", ""),
            request=request,
        )
        if serializer.validated_data.get("ejecutar_ahora"):
            execute_habeas_request(req, user=request.user, request=request)
        return Response(HabeasDataRequestSerializer(req, context={"request": request}).data)

    @extend_schema(
        request=HabeasDataRequestRejectSerializer,
        responses=HabeasDataRequestSerializer,
        tags=["Contactos - Habeas Data"],
    )
    @action(detail=True, methods=["post"])
    def rechazar(self, request, pk=None):
        req = self.get_object()
        serializer = HabeasDataRequestRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reject_habeas_request(
            req,
            user=request.user,
            decision_nota=serializer.validated_data["decision_nota"],
            request=request,
        )
        return Response(HabeasDataRequestSerializer(req, context={"request": request}).data)

    @extend_schema(
        request=HabeasDataRequestDecisionSerializer,
        responses=HabeasDataRequestSerializer,
        tags=["Contactos - Habeas Data"],
    )
    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        req = self.get_object()
        serializer = HabeasDataRequestDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cancel_habeas_request(
            req,
            user=request.user,
            decision_nota=serializer.validated_data.get("decision_nota", ""),
            request=request,
        )
        return Response(HabeasDataRequestSerializer(req, context={"request": request}).data)

    @extend_schema(
        request=HabeasDataRequestExecuteSerializer,
        responses=HabeasDataRequestSerializer,
        tags=["Contactos - Habeas Data"],
    )
    @action(detail=True, methods=["post"])
    def ejecutar(self, request, pk=None):
        req = self.get_object()
        serializer = HabeasDataRequestExecuteSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        execute_habeas_request(
            req,
            user=request.user,
            formato=serializer.validated_data.get("formato"),
            request=request,
        )
        return Response(HabeasDataRequestSerializer(req, context={"request": request}).data)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="formato",
                type=str,
                enum=["json", "csv"],
                required=False,
                description="Formato de descarga (por defecto usa el de la solicitud).",
            )
        ],
        responses={(200, "application/json"): bytes, (200, "text/csv"): bytes},
        tags=["Contactos - Habeas Data"],
    )
    @action(detail=True, methods=["get"])
    def descargar(self, request, pk=None):
        req = self.get_object()
        if req.tipo != HabeasDataRequest.Tipo.EXPORTAR:
            return Response(
                {"detail": "Solo las solicitudes de tipo exportación permiten descargar archivo."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        formato = request.query_params.get("formato")
        _, file_tuple = execute_habeas_request(
            req,
            user=request.user,
            formato=formato,
            request=request,
        )
        content, content_type, filename = file_tuple
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
