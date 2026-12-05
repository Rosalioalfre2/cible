import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import connection
from django.db.models import F, Q
from django.http import FileResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import registrar_evento_seguridad
from apps.core.models import Department, User
from apps.core.permissions import HasActiveOrganization, HasPermissionCode, require_permission
from apps.core.storage import verify_inbox_attachment_signature
from apps.core.viewsets import OrgScopedModelViewSet
from apps.inbox.models import ACDRule, Conversation, InternalNote, Message, QuickReply, SLAPolicy
from apps.inbox.realtime import publish_inbox_event
from apps.inbox.serializers import (
    ACDRuleSerializer,
    AssignConversationSerializer,
    ConversationSerializer,
    InboxHealthSerializer,
    InternalNoteSerializer,
    MessageSerializer,
    PauseBotSerializer,
    QuickReplyRenderRequestSerializer,
    QuickReplySerializer,
    SendMessageRequestSerializer,
    SLAPolicySerializer,
)
from apps.inbox.services import (
    apply_sla_to_conversation,
    assign_conversation_acd,
    create_internal_note,
    pause_bot,
    render_quick_reply,
    resume_bot,
    send_conversation_message,
)


class InboxHealthView(APIView):
    """Endpoint de salud y readiness del Inbox (verifica BD y esquema Procrastinate)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses=InboxHealthSerializer, tags=["Sistema"])
    def get(self, request):
        db_status = "ok"
        procrastinate_status = "not_migrated"

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            tables = set(connection.introspection.table_names())
            if "procrastinate_jobs" in tables:
                procrastinate_status = "migrated"
        except Exception:
            db_status = "error"
            procrastinate_status = "error"

        overall = "ok" if (db_status == "ok" and procrastinate_status == "migrated") else "degraded"
        http_status = (
            status.HTTP_200_OK if db_status == "ok" else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        return Response(
            {
                "status": overall,
                "app_env": settings.APP_ENV,
                "outbound_mode": settings.OUTBOUND_MODE,
                "database": db_status,
                "database_vendor": connection.vendor,
                "procrastinate": procrastinate_status,
                "sse_backend": (
                    "postgresql_listen_notify"
                    if connection.vendor == "postgresql"
                    else "in_memory_fallback"
                ),
            },
            status=http_status,
        )


class ConversationViewSet(OrgScopedModelViewSet):
    org_model = Conversation
    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "inbox:conversacion:ver",
        "retrieve": "inbox:conversacion:ver",
        "resumen": "inbox:conversacion:ver",
        "create": "inbox:conversacion:responder",
        "update": "inbox:conversacion:responder",
        "partial_update": "inbox:conversacion:responder",
        "destroy": "inbox:conversacion:asignar",
        "leer": "inbox:conversacion:responder",
        "asignar": "inbox:conversacion:asignar",
        "pausar_bot": "inbox:conversacion:responder",
        "reanudar_bot": "inbox:conversacion:responder",
        "resolver": "inbox:conversacion:responder",
        "reabrir": "inbox:conversacion:responder",
    }

    def get_permissions(self):
        if self.action in ("mensajes", "notas"):
            if self.request.method in ("GET", "HEAD", "OPTIONS"):
                return [
                    IsAuthenticated(),
                    HasActiveOrganization(),
                    require_permission("inbox:conversacion:ver")(),
                ]
            return [
                IsAuthenticated(),
                HasActiveOrganization(),
                require_permission("inbox:conversacion:responder")(),
            ]
        return super().get_permissions()

    def _base_visible_queryset(self):
        user = self.request.user
        qs = super().get_queryset().select_related(
            "canal", "departamento", "asignado_a", "sla_policy", "bot_pausado_por"
        )
        if not user.has_perm_code("inbox:conversacion:ver_todas"):
            dept_ids = list(user.departamentos.values_list("id", flat=True))
            qs = qs.filter(
                Q(asignado_a=user)
                | (Q(asignado_a__isnull=True) & (Q(departamento_id__in=dept_ids) | Q(departamento__isnull=True)))
            )
        return qs

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Conversation.objects.none()
        qs = self._base_visible_queryset()

        params = self.request.query_params
        estado = params.get("estado", "").strip()
        if estado:
            qs = qs.filter(estado=estado)
        canal_id = params.get("canal")
        if canal_id:
            qs = qs.filter(canal_id=canal_id)
        tipo_canal = params.get("tipo_canal", "").strip()
        if tipo_canal:
            qs = qs.filter(canal__tipo__in=[x.strip() for x in tipo_canal.split(",") if x.strip()])
        departamento_id = params.get("departamento")
        if departamento_id:
            qs = qs.filter(departamento_id=departamento_id)
        asignado_a = params.get("asignado_a")
        if asignado_a:
            qs = qs.filter(asignado_a_id=asignado_a)
        if params.get("sin_asignar") == "true":
            qs = qs.filter(asignado_a__isnull=True)
        if params.get("mios") == "true":
            qs = qs.filter(asignado_a=self.request.user)
        prioridad = params.get("prioridad", "").strip()
        if prioridad:
            qs = qs.filter(prioridad=prioridad)
        bot_pausado = params.get("bot_pausado")
        if bot_pausado in ("true", "false"):
            qs = qs.filter(bot_pausado=(bot_pausado == "true"))
        sla_incumplido = params.get("sla_incumplido")
        if sla_incumplido in ("true", "false"):
            qs = qs.filter(sla_incumplido=(sla_incumplido == "true"))
        search = params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(contacto_nombre__icontains=search)
                | Q(contacto_telefono__icontains=search)
                | Q(contacto_external_id__icontains=search)
                | Q(asunto__icontains=search)
                | Q(ultimo_mensaje_texto__icontains=search)
            )
        return qs

    def perform_create(self, serializer):
        conv = serializer.save(organizacion=self.request.user.organizacion)
        apply_sla_to_conversation(conv)
        if not conv.asignado_a_id:
            assign_conversation_acd(conv)
        publish_inbox_event(
            conv.organizacion_id,
            "conversation.created",
            {
                "conversacion_id": conv.id,
                "canal_id": conv.canal_id,
                "asignado_a_id": conv.asignado_a_id,
                "departamento_id": conv.departamento_id,
                "estado": conv.estado,
            },
        )

    @extend_schema(responses={200: dict}, tags=["Inbox"])
    @action(detail=False, methods=["get"])
    def resumen(self, request):
        qs = self._base_visible_queryset()
        now = timezone.now()
        return Response(
            {
                "abiertas": qs.filter(estado=Conversation.Estado.ABIERTA).count(),
                "pendientes": qs.filter(estado=Conversation.Estado.PENDIENTE).count(),
                "resueltas": qs.filter(estado=Conversation.Estado.RESUELTA).count(),
                "sin_asignar": qs.filter(
                    estado__in=[Conversation.Estado.ABIERTA, Conversation.Estado.PENDIENTE],
                    asignado_a__isnull=True,
                ).count(),
                "mias": qs.filter(
                    estado__in=[Conversation.Estado.ABIERTA, Conversation.Estado.PENDIENTE],
                    asignado_a=request.user,
                ).count(),
                "con_no_leidos": qs.filter(no_leidos__gt=0).count(),
                "bot_pausado": qs.filter(bot_pausado=True).count(),
                "sla_incumplido": qs.filter(
                    Q(sla_incumplido=True)
                    | Q(
                        primera_respuesta_en__isnull=True,
                        sla_primera_respuesta_vence_en__lt=now,
                    )
                ).count(),
            }
        )

    @extend_schema(
        request=SendMessageRequestSerializer,
        responses={200: MessageSerializer(many=True), 201: MessageSerializer},
        tags=["Inbox"],
    )
    @action(
        detail=True,
        methods=["get", "post"],
        parser_classes=[MultiPartParser, FormParser, JSONParser],
    )
    def mensajes(self, request, pk=None):
        conversation = self.get_object()
        if request.method == "GET":
            qs = Message.objects.filter(conversacion=conversation).select_related("autor_usuario")
            page = self.paginate_queryset(qs)
            if page is not None:
                return self.get_paginated_response(
                    MessageSerializer(page, many=True, context={"request": request}).data
                )
            return Response(MessageSerializer(qs, many=True, context={"request": request}).data)

        serializer = SendMessageRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if data.get("pausar_bot"):
            pause_bot(conversation, user=request.user, motivo="Pausado al responder manualmente")

        message, _result = send_conversation_message(
            conversation,
            contenido=data.get("contenido", ""),
            tipo=data.get("tipo", Message.TipoMensaje.TEXT),
            autor_usuario=request.user,
            es_bot=False,
            archivo=data.get("archivo"),
            media_url=data.get("media_url", ""),
            metadata=data.get("metadata") or {},
        )
        return Response(
            MessageSerializer(message, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=None, responses=ConversationSerializer, tags=["Inbox"])
    @action(detail=True, methods=["post"])
    def leer(self, request, pk=None):
        conversation = self.get_object()
        conversation.no_leidos = 0
        conversation.save(update_fields=["no_leidos", "actualizado_en"])
        publish_inbox_event(
            conversation.organizacion_id,
            "conversation.read",
            {
                "conversacion_id": conversation.id,
                "asignado_a_id": conversation.asignado_a_id,
                "departamento_id": conversation.departamento_id,
                "no_leidos": 0,
            },
        )
        return Response(ConversationSerializer(conversation, context={"request": request}).data)

    @extend_schema(
        request=AssignConversationSerializer,
        responses=ConversationSerializer,
        tags=["Inbox"],
    )
    @action(detail=True, methods=["post"])
    def asignar(self, request, pk=None):
        conversation = self.get_object()
        serializer = AssignConversationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if "departamento_id" in data:
            dep_id = data["departamento_id"]
            if dep_id is None:
                conversation.departamento = None
            else:
                dep = Department.objects.filter(
                    id=dep_id, organizacion_id=request.user.organizacion_id
                ).first()
                if not dep:
                    return Response(
                        {"detail": "Departamento no encontrado en tu organización."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                conversation.departamento = dep
            conversation.save(update_fields=["departamento", "actualizado_en"])

        if data.get("automatico"):
            chosen = assign_conversation_acd(conversation, force=True)
            if not chosen:
                return Response(
                    {"detail": "No hay asesores disponibles según las reglas ACD configuradas."},
                    status=status.HTTP_409_CONFLICT,
                )
        elif "usuario_id" in data:
            uid = data["usuario_id"]
            if uid is None:
                conversation.asignado_a = None
            else:
                target = User.objects.filter(
                    id=uid, organizacion_id=request.user.organizacion_id, is_active=True
                ).first()
                if not target:
                    return Response(
                        {"detail": "Asesor no encontrado o inactivo en tu organización."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                conversation.asignado_a = target
            conversation.save(update_fields=["asignado_a", "actualizado_en"])
            Message.objects.create(
                organizacion=conversation.organizacion,
                conversacion=conversation,
                direccion=Message.Direccion.SISTEMA,
                tipo=Message.TipoMensaje.SYSTEM,
                contenido=(
                    f"Conversación asignada a {conversation.asignado_a.nombre_completo or conversation.asignado_a.email}."
                    if conversation.asignado_a
                    else "Conversación liberada (sin asignar)."
                ),
                autor_usuario=request.user,
                estado_entrega=Message.EstadoEntrega.RECIBIDO,
            )
            publish_inbox_event(
                conversation.organizacion_id,
                "conversation.assigned",
                {
                    "conversacion_id": conversation.id,
                    "asignado_a_id": conversation.asignado_a_id,
                    "departamento_id": conversation.departamento_id,
                    "automatico": False,
                },
            )

        registrar_evento_seguridad(
            request,
            evento="CONVERSATION_ASSIGNED",
            detalle={
                "conversacion_id": conversation.id,
                "asignado_a_id": conversation.asignado_a_id,
                "departamento_id": conversation.departamento_id,
                "automatico": bool(data.get("automatico")),
            },
        )
        conversation.refresh_from_db()
        return Response(ConversationSerializer(conversation, context={"request": request}).data)

    @extend_schema(request=PauseBotSerializer, responses=ConversationSerializer, tags=["Inbox"])
    @action(detail=True, methods=["post"], url_path="pausar-bot")
    def pausar_bot(self, request, pk=None):
        conversation = self.get_object()
        serializer = PauseBotSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pause_bot(
            conversation,
            user=request.user,
            minutos=serializer.validated_data.get("minutos"),
            motivo=serializer.validated_data.get("motivo", ""),
        )
        return Response(ConversationSerializer(conversation, context={"request": request}).data)

    @extend_schema(request=None, responses=ConversationSerializer, tags=["Inbox"])
    @action(detail=True, methods=["post"], url_path="reanudar-bot")
    def reanudar_bot(self, request, pk=None):
        conversation = self.get_object()
        resume_bot(conversation, user=request.user)
        return Response(ConversationSerializer(conversation, context={"request": request}).data)

    @extend_schema(request=None, responses=ConversationSerializer, tags=["Inbox"])
    @action(detail=True, methods=["post"])
    def resolver(self, request, pk=None):
        conversation = self.get_object()
        now = timezone.now()
        conversation.estado = Conversation.Estado.RESUELTA
        conversation.resuelta_en = now
        if conversation.sla_resolucion_vence_en and now > conversation.sla_resolucion_vence_en:
            conversation.sla_incumplido = True
        conversation.save(
            update_fields=["estado", "resuelta_en", "sla_incumplido", "actualizado_en"]
        )
        publish_inbox_event(
            conversation.organizacion_id,
            "conversation.resolved",
            {
                "conversacion_id": conversation.id,
                "estado": conversation.estado,
                "asignado_a_id": conversation.asignado_a_id,
                "departamento_id": conversation.departamento_id,
            },
        )
        return Response(ConversationSerializer(conversation, context={"request": request}).data)

    @extend_schema(request=None, responses=ConversationSerializer, tags=["Inbox"])
    @action(detail=True, methods=["post"])
    def reabrir(self, request, pk=None):
        conversation = self.get_object()
        conversation.estado = Conversation.Estado.ABIERTA
        conversation.resuelta_en = None
        conversation.save(update_fields=["estado", "resuelta_en", "actualizado_en"])
        publish_inbox_event(
            conversation.organizacion_id,
            "conversation.reopened",
            {
                "conversacion_id": conversation.id,
                "estado": conversation.estado,
                "asignado_a_id": conversation.asignado_a_id,
                "departamento_id": conversation.departamento_id,
            },
        )
        return Response(ConversationSerializer(conversation, context={"request": request}).data)

    @extend_schema(
        request=InternalNoteSerializer,
        responses={200: InternalNoteSerializer(many=True), 201: InternalNoteSerializer},
        tags=["Inbox"],
    )
    @action(detail=True, methods=["get", "post"])
    def notas(self, request, pk=None):
        conversation = self.get_object()
        if request.method == "GET":
            qs = (
                InternalNote.objects.filter(conversacion=conversation)
                .select_related("autor")
                .prefetch_related("menciones")
            )
            return Response(InternalNoteSerializer(qs, many=True, context={"request": request}).data)

        serializer = InternalNoteSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        explicit_users = serializer.validated_data.get("menciones_ids", [])
        note = create_internal_note(
            conversation,
            autor=request.user,
            contenido=serializer.validated_data["contenido"],
            menciones_ids=[u.id for u in explicit_users],
        )
        note = InternalNote.objects.select_related("autor").prefetch_related("menciones").get(
            id=note.id
        )
        return Response(
            InternalNoteSerializer(note, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class QuickReplyViewSet(OrgScopedModelViewSet):
    org_model = QuickReply
    serializer_class = QuickReplySerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "inbox:conversacion:ver",
        "retrieve": "inbox:conversacion:ver",
        "render": "inbox:conversacion:ver",
        "create": "inbox:respuesta_rapida:gestionar",
        "update": "inbox:respuesta_rapida:gestionar",
        "partial_update": "inbox:respuesta_rapida:gestionar",
        "destroy": "inbox:respuesta_rapida:gestionar",
    }

    def get_queryset(self):
        qs = super().get_queryset().select_related("departamento")
        params = self.request.query_params
        categoria = params.get("categoria", "").strip()
        if categoria:
            qs = qs.filter(categoria=categoria)
        departamento = params.get("departamento")
        if departamento:
            qs = qs.filter(Q(departamento_id=departamento) | Q(departamento__isnull=True))
        activo = params.get("activo")
        if activo in ("true", "false"):
            qs = qs.filter(activo=(activo == "true"))
        search = params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(atajo__icontains=search)
                | Q(titulo__icontains=search)
                | Q(contenido__icontains=search)
            )
        return qs

    def perform_create(self, serializer):
        serializer.save(
            organizacion=self.get_organizacion(),
            creado_por=self.request.user,
        )

    @extend_schema(
        request=QuickReplyRenderRequestSerializer,
        responses={200: dict},
        tags=["Respuestas Rápidas"],
    )
    @action(detail=True, methods=["post"])
    def render(self, request, pk=None):
        quick_reply = self.get_object()
        serializer = QuickReplyRenderRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conv = None
        conv_id = serializer.validated_data.get("conversacion_id")
        if conv_id:
            conv = Conversation.objects.filter(
                id=conv_id, organizacion_id=self.get_organizacion_id()
            ).first()
        rendered = render_quick_reply(quick_reply, conversation=conv, user=request.user)
        QuickReply.objects.filter(id=quick_reply.id).update(usos_count=F("usos_count") + 1)
        return Response({"atajo": quick_reply.atajo, "contenido_renderizado": rendered})


class SLAPolicyViewSet(OrgScopedModelViewSet):
    org_model = SLAPolicy
    serializer_class = SLAPolicySerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "inbox:conversacion:ver",
        "retrieve": "inbox:conversacion:ver",
        "create": "inbox:sla:gestionar",
        "update": "inbox:sla:gestionar",
        "partial_update": "inbox:sla:gestionar",
        "destroy": "inbox:sla:gestionar",
    }

    def get_queryset(self):
        return super().get_queryset().select_related("departamento")


class ACDRuleViewSet(OrgScopedModelViewSet):
    org_model = ACDRule
    serializer_class = ACDRuleSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "inbox:conversacion:ver",
        "retrieve": "inbox:conversacion:ver",
        "create": "inbox:sla:gestionar",
        "update": "inbox:sla:gestionar",
        "partial_update": "inbox:sla:gestionar",
        "destroy": "inbox:sla:gestionar",
    }

    def get_queryset(self):
        return super().get_queryset().select_related("departamento", "canal")


class InboxAttachmentView(APIView):
    """Entrega controlada de adjuntos privados de inbox y correo, aislada por organización."""

    permission_classes = [AllowAny]

    @extend_schema(responses={200: OpenApiTypes.BINARY}, tags=["Inbox"])
    def get(self, request, mensaje_id: int):
        raw_idx = request.query_params.get("idx")
        idx: int | None = None
        if raw_idx is not None and raw_idx != "":
            try:
                idx = int(raw_idx)
                if idx < 0:
                    raise ValueError
            except ValueError:
                return Response(
                    {"detail": "Índice de adjunto inválido."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        msg = (
            Message.objects.unscoped()
            .select_related("organizacion", "conversacion")
            .filter(pk=mensaje_id)
            .first()
        )

        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            if not user.organizacion_id:
                return Response(
                    {"detail": "Tu cuenta no está asociada a una organización."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if not user.organizacion.activo:
                return Response(
                    {"detail": "Tu organización se encuentra suspendida."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if not user.has_perm_code("inbox:conversacion:ver"):
                return Response(
                    {"detail": "No tienes permisos para acceder a adjuntos de la bandeja."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if not msg or msg.organizacion_id != user.organizacion_id:
                return Response(
                    {"detail": "Adjunto no encontrado."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            if not user.has_perm_code("inbox:conversacion:ver_todas"):
                conv = msg.conversacion
                dept_ids = set(user.departamentos.values_list("id", flat=True))
                allowed = conv.asignado_a_id == user.id or (
                    conv.asignado_a_id is None
                    and (conv.departamento_id is None or conv.departamento_id in dept_ids)
                )
                if not allowed:
                    return Response(
                        {"detail": "Adjunto no encontrado."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
        else:
            sig = (request.query_params.get("sig") or "").strip()
            if not sig:
                return Response(
                    {"detail": "Autenticación o firma temporal requerida."},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            if not msg or not verify_inbox_attachment_signature(
                sig,
                mensaje_id=mensaje_id,
                organizacion_id=msg.organizacion_id,
                idx=idx,
            ):
                return Response(
                    {"detail": "Firma de adjunto inválida o expirada."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if not msg.organizacion.activo:
                return Response(
                    {"detail": "Tu organización se encuentra suspendida."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        if idx is not None:
            attachments = (msg.metadata or {}).get("attachments") or []
            if not isinstance(attachments, list) or idx >= len(attachments):
                return Response({"detail": "Adjunto no encontrado."}, status=status.HTTP_404_NOT_FOUND)
            att = attachments[idx] or {}
            rel_path = str(att.get("path") or "").lstrip("/")
            if not rel_path or not default_storage.exists(rel_path):
                return Response({"detail": "Archivo no disponible."}, status=status.HTTP_404_NOT_FOUND)
            media_root = Path(settings.MEDIA_ROOT).resolve()
            resolved = Path(default_storage.path(rel_path)).resolve()
            if not resolved.is_relative_to(media_root):
                return Response({"detail": "Ruta inválida."}, status=status.HTTP_403_FORBIDDEN)
            fh = default_storage.open(rel_path, "rb")
            filename = Path(str(att.get("filename") or resolved.name)).name
            ctype = str(att.get("mime") or "") or mimetypes.guess_type(filename)[0] or "application/octet-stream"
        else:
            if not msg.archivo or not default_storage.exists(msg.archivo.name):
                return Response({"detail": "Archivo no disponible."}, status=status.HTTP_404_NOT_FOUND)
            fh = msg.archivo.open("rb")
            filename = Path(msg.archivo.name).name
            ctype = msg.media_mime or mimetypes.guess_type(filename)[0] or "application/octet-stream"

        resp = FileResponse(fh, content_type=ctype)
        resp["Content-Disposition"] = f'inline; filename="{filename}"'
        resp["X-Content-Type-Options"] = "nosniff"
        resp["Cache-Control"] = "private, max-age=300"
        return resp
