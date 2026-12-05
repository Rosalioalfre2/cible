import hmac
import json
import logging

import httpx
from django.conf import settings
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.channels.adapters import DEFAULT_META_GRAPH_URL, DEFAULT_META_GRAPH_VERSION
from apps.channels.email import (
    build_oauth_authorize_url,
    complete_oauth_callback,
    process_email_unsubscribe,
    render_email_template,
    sync_email_account,
    test_email_account_connection,
)
from apps.channels.evolution import (
    EvolutionAPIClient,
    EvolutionAPIError,
    evolution_webhook_secret,
    parse_evolution_webhook_payload,
)
from apps.channels.meta import (
    NormalizedInboundEvent,
    extract_meta_channel_identifiers,
    parse_meta_webhook_payload,
    verify_meta_hmac_signature,
)
from apps.channels.models import (
    Channel,
    EmailAccount,
    EmailTemplate,
    OutboundCapture,
    WebhookEventLog,
)
from apps.channels.observability import log_structured
from apps.channels.serializers import (
    ChannelSerializer,
    ChannelTestResponseSerializer,
    EmailAccountSerializer,
    EmailOAuthCallbackRequestSerializer,
    EmailOAuthCallbackResponseSerializer,
    EmailOAuthStartRequestSerializer,
    EmailOAuthStartResponseSerializer,
    EmailSyncResponseSerializer,
    EmailTemplateRenderRequestSerializer,
    EmailTemplateRenderResponseSerializer,
    EmailTemplateSerializer,
    EvolutionQRResponseSerializer,
    OutboundCaptureSerializer,
    TelegramWebhookRegisterResponseSerializer,
    UnsubscribeResponseSerializer,
    WebchatInboundSerializer,
    WebhookEventLogSerializer,
)
from apps.channels.signals import meta_webhook_recibido
from apps.channels.tasks import encolar_sincronizacion_correo
from apps.channels.telegram import (
    TelegramAPIClient,
    TelegramAPIError,
    parse_telegram_update,
    verify_telegram_secret_token,
)
from apps.channels.throttles import (
    EmailTestRateThrottle,
    WebchatRateThrottle,
    WebhookRateThrottle,
)
from apps.channels.validators import check_webhook_body_size
from apps.core.audit import registrar_evento_seguridad
from apps.core.models import Organization
from apps.core.permissions import HasPermissionCode, require_permission
from apps.core.tenancy import org_context
from apps.core.viewsets import OrgScopedModelViewSet, OrgScopedReadOnlyModelViewSet

logger = logging.getLogger("apps.channels.webhooks")


def _sanitize_headers(request) -> dict[str, str]:
    allowed = ("CONTENT_TYPE", "CONTENT_LENGTH", "HTTP_USER_AGENT", "HTTP_X_HUB_SIGNATURE_256")
    return {k: str(request.META.get(k, ""))[:200] for k in allowed if k in request.META}


class ChannelViewSet(OrgScopedModelViewSet):
    org_model = Channel
    serializer_class = ChannelSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "canales:canal:ver",
        "retrieve": "canales:canal:ver",
        "estado_conexion": "canales:canal:ver",
        "webhook_info": "canales:canal:ver",
        "create": "canales:canal:gestionar",
        "update": "canales:canal:gestionar",
        "partial_update": "canales:canal:gestionar",
        "destroy": "canales:canal:gestionar",
        "probar": "canales:canal:gestionar",
        "conectar_qr": "canales:canal:gestionar",
        "registrar_webhook": "canales:canal:gestionar",
        "desconectar": "canales:canal:gestionar",
    }

    def get_queryset(self):
        qs = super().get_queryset().select_related("departamento_default")
        tipo = self.request.query_params.get("tipo", "").strip()
        if tipo:
            qs = qs.filter(tipo=tipo)
        estado = self.request.query_params.get("estado", "").strip()
        if estado:
            qs = qs.filter(estado=estado)
        activo = self.request.query_params.get("activo")
        if activo in ("true", "false"):
            qs = qs.filter(activo=(activo == "true"))
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(nombre__icontains=search)
                | Q(numero_telefono__icontains=search)
                | Q(nombre_cuenta__icontains=search)
            )
        return qs

    def perform_create(self, serializer):
        channel = serializer.save(organizacion=self.get_organizacion())
        registrar_evento_seguridad(
            self.request,
            evento="CHANNEL_CREATED",
            detalle={"canal_id": channel.id, "tipo": channel.tipo, "nombre": channel.nombre},
        )

    def perform_update(self, serializer):
        channel = serializer.save()
        registrar_evento_seguridad(
            self.request,
            evento="CHANNEL_UPDATED",
            detalle={"canal_id": channel.id, "tipo": channel.tipo, "nombre": channel.nombre},
        )

    def destroy(self, request, *args, **kwargs):
        channel = self.get_object()
        cid, nombre, tipo = channel.id, channel.nombre, channel.tipo
        response = super().destroy(request, *args, **kwargs)
        registrar_evento_seguridad(
            request,
            evento="CHANNEL_DELETED",
            detalle={"canal_id": cid, "tipo": tipo, "nombre": nombre},
        )
        return response

    @extend_schema(request=None, responses=ChannelTestResponseSerializer, tags=["Canales"])
    @action(detail=True, methods=["post"])
    def probar(self, request, pk=None):
        channel = self.get_object()
        if channel.tipo == Channel.TipoCanal.WEBCHAT:
            channel.estado = Channel.EstadoConexion.CONECTADO
            channel.ultimo_error = ""
            channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            return Response(
                {
                    "ok": True,
                    "modo": settings.OUTBOUND_MODE,
                    "estado": channel.estado,
                    "detalle": "Canal WebChat activo y listo para recibir mensajes.",
                    "datos": {"webhook_public_token": channel.webhook_public_token},
                }
            )

        if channel.tipo == Channel.TipoCanal.WHATSAPP_QR:
            client = EvolutionAPIClient(channel)
            try:
                state_data = client.get_connection_state()
                channel.estado = state_data.get("estado", channel.estado)
                channel.ultimo_error = ""
                channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
                return Response(
                    {
                        "ok": True,
                        "modo": settings.OUTBOUND_MODE,
                        "estado": channel.estado,
                        "detalle": "Conexión verificada con Evolution API.",
                        "datos": state_data,
                    }
                )
            except EvolutionAPIError as exc:
                channel.estado = Channel.EstadoConexion.ERROR
                channel.ultimo_error = str(exc)
                channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
                return Response(
                    {
                        "ok": False,
                        "modo": settings.OUTBOUND_MODE,
                        "estado": channel.estado,
                        "detalle": str(exc),
                    },
                    status=status.HTTP_502_BAD_GATEWAY,
                )

        if channel.tipo == Channel.TipoCanal.TELEGRAM:
            missing = []
            if not channel.access_token:
                missing.append("access_token (Bot Token)")
            if not channel.app_secret:
                missing.append("app_secret (Secret Token)")
            if missing:
                return Response(
                    {
                        "ok": False,
                        "modo": settings.OUTBOUND_MODE,
                        "estado": Channel.EstadoConexion.ERROR,
                        "detalle": f"Faltan datos obligatorios del bot de Telegram: {', '.join(missing)}.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            tg_client = TelegramAPIClient(channel)
            try:
                me_data = tg_client.get_me()
                bot_info = me_data.get("result") or {}
                if bot_info.get("id") and not channel.external_id:
                    channel.external_id = str(bot_info["id"])
                if bot_info.get("username") and not channel.nombre_cuenta:
                    channel.nombre_cuenta = f"@{bot_info['username']}"
                channel.estado = Channel.EstadoConexion.CONECTADO
                channel.ultimo_error = ""
                channel.save(
                    update_fields=[
                        "external_id",
                        "nombre_cuenta",
                        "estado",
                        "ultimo_error",
                        "actualizado_en",
                    ]
                )
                return Response(
                    {
                        "ok": True,
                        "modo": settings.OUTBOUND_MODE,
                        "estado": channel.estado,
                        "detalle": (
                            "Bot de Telegram verificado en modo captura (sin llamadas externas)."
                            if settings.OUTBOUND_MODE != "live"
                            else "Conexión verificada correctamente con Telegram Bot API."
                        ),
                        "datos": me_data,
                    }
                )
            except TelegramAPIError as exc:
                channel.estado = Channel.EstadoConexion.ERROR
                channel.ultimo_error = str(exc)
                channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
                return Response(
                    {
                        "ok": False,
                        "modo": settings.OUTBOUND_MODE,
                        "estado": channel.estado,
                        "detalle": str(exc),
                    },
                    status=status.HTTP_502_BAD_GATEWAY,
                )

        if channel.tipo == Channel.TipoCanal.EMAIL:
            email_acc = EmailAccount.objects.filter(canal=channel).first()
            if not email_acc:
                return Response(
                    {
                        "ok": False,
                        "modo": settings.OUTBOUND_MODE,
                        "estado": Channel.EstadoConexion.ERROR,
                        "detalle": "Este canal de correo aún no tiene una cuenta EmailAccount vinculada.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            res = test_email_account_connection(email_acc)
            return Response(res, status=status.HTTP_200_OK if res["ok"] else status.HTTP_502_BAD_GATEWAY)

        # Canales Meta (WhatsApp Cloud, Instagram, Messenger)
        missing = []
        if not channel.external_id:
            missing.append("external_id")
        if not channel.access_token:
            missing.append("access_token")
        if not channel.app_secret:
            missing.append("app_secret")
        if missing:
            return Response(
                {
                    "ok": False,
                    "modo": settings.OUTBOUND_MODE,
                    "estado": Channel.EstadoConexion.ERROR,
                    "detalle": f"Faltan datos obligatorios del canal: {', '.join(missing)}.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if settings.OUTBOUND_MODE != "live":
            channel.estado = Channel.EstadoConexion.CONECTADO
            channel.ultimo_error = ""
            channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            return Response(
                {
                    "ok": True,
                    "modo": settings.OUTBOUND_MODE,
                    "estado": channel.estado,
                    "detalle": "Validación exitosa en modo captura (sin llamadas externas a Meta).",
                    "datos": {"external_id": channel.external_id},
                }
            )

        base_url = (channel.api_base_url or DEFAULT_META_GRAPH_URL).rstrip("/")
        version = (channel.configuracion or {}).get("graph_api_version") or DEFAULT_META_GRAPH_VERSION
        url = f"{base_url}/{version}/{channel.external_id}"
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    url,
                    headers={"Authorization": f"Bearer {channel.access_token}"},
                )
            resp.raise_for_status()
            channel.estado = Channel.EstadoConexion.CONECTADO
            channel.ultimo_error = ""
            channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            return Response(
                {
                    "ok": True,
                    "modo": settings.OUTBOUND_MODE,
                    "estado": channel.estado,
                    "detalle": "Conexión verificada correctamente con Meta Graph API.",
                    "datos": resp.json() if resp.content else {},
                }
            )
        except httpx.HTTPError as exc:
            channel.estado = Channel.EstadoConexion.ERROR
            channel.ultimo_error = str(exc)
            channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            return Response(
                {
                    "ok": False,
                    "modo": settings.OUTBOUND_MODE,
                    "estado": channel.estado,
                    "detalle": f"No se pudo conectar con Meta Graph API: {exc}",
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

    @extend_schema(request=None, responses=EvolutionQRResponseSerializer, tags=["Canales"])
    @action(detail=True, methods=["post"], url_path="conectar-qr")
    def conectar_qr(self, request, pk=None):
        channel = self.get_object()
        if channel.tipo != Channel.TipoCanal.WHATSAPP_QR:
            return Response(
                {"detail": "La conexión por código QR solo aplica a canales WhatsApp QR (Evolution)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if channel.uses_shared_evolution:
            canonical = channel.shared_evolution_instance_name
            if channel.external_id != canonical:
                channel.external_id = canonical
                channel.save(update_fields=["external_id"])
        elif not channel.external_id:
            channel.external_id = channel.shared_evolution_instance_name
            channel.save(update_fields=["external_id"])

        webhook_path = f"/api/channels/webhooks/evolution/{channel.webhook_public_token}/"
        # Evolution corre en otro contenedor: no puede llamar a "localhost" del navegador.
        evolution_base = getattr(settings, "EVOLUTION_WEBHOOK_BASE_URL", "")
        webhook_url = (
            f"{evolution_base.rstrip('/')}{webhook_path}"
            if evolution_base
            else request.build_absolute_uri(webhook_path)
        )
        client = EvolutionAPIClient(channel)
        try:
            client.create_instance(webhook_url=webhook_url)
            qr_data = client.fetch_qr_code()
            channel.estado = Channel.EstadoConexion.PENDIENTE_QR
            channel.ultimo_error = ""
            channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            registrar_evento_seguridad(
                request,
                evento="CHANNEL_QR_REQUESTED",
                detalle={"canal_id": channel.id, "instance": client.instance_name},
            )
            return Response(qr_data)
        except EvolutionAPIError as exc:
            channel.estado = Channel.EstadoConexion.ERROR
            channel.ultimo_error = str(exc)
            channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    @extend_schema(request=None, responses={200: dict}, tags=["Canales"])
    @action(detail=True, methods=["get"], url_path="estado-conexion")
    def estado_conexion(self, request, pk=None):
        channel = self.get_object()
        if channel.tipo == Channel.TipoCanal.WHATSAPP_QR:
            client = EvolutionAPIClient(channel)
            try:
                data = client.get_connection_state()
                if data.get("estado") and data["estado"] != channel.estado:
                    channel.estado = data["estado"]
                    channel.save(update_fields=["estado", "actualizado_en"])
                return Response(data)
            except EvolutionAPIError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        return Response(
            {
                "canal_id": channel.id,
                "tipo": channel.tipo,
                "estado": channel.estado,
                "ultimo_webhook_en": channel.ultimo_webhook_en,
                "ultimo_error": channel.ultimo_error,
            }
        )

    @extend_schema(request=None, responses=TelegramWebhookRegisterResponseSerializer, tags=["Canales"])
    @action(detail=True, methods=["post"], url_path="registrar-webhook")
    def registrar_webhook(self, request, pk=None):
        channel = self.get_object()
        if channel.tipo != Channel.TipoCanal.TELEGRAM:
            return Response(
                {"detail": "El registro de webhook Bot API solo aplica a canales Telegram."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        webhook_url = request.build_absolute_uri(
            f"/api/channels/webhooks/telegram/{channel.webhook_public_token}/"
        )
        tg_client = TelegramAPIClient(channel)
        try:
            res = tg_client.set_webhook(
                webhook_url=webhook_url,
                secret_token=channel.app_secret,
            )
            channel.estado = Channel.EstadoConexion.CONECTADO
            channel.ultimo_error = ""
            channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            registrar_evento_seguridad(
                request,
                evento="CHANNEL_TELEGRAM_WEBHOOK_SET",
                detalle={"canal_id": channel.id, "captured": bool(res.get("captured"))},
            )
            return Response(res)
        except TelegramAPIError as exc:
            channel.estado = Channel.EstadoConexion.ERROR
            channel.ultimo_error = str(exc)
            channel.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=None, responses={200: dict}, tags=["Canales"])
    @action(detail=True, methods=["post"])
    def desconectar(self, request, pk=None):
        channel = self.get_object()
        if channel.tipo == Channel.TipoCanal.WHATSAPP_QR:
            client = EvolutionAPIClient(channel)
            try:
                client.logout_instance()
            except EvolutionAPIError:
                pass
        elif channel.tipo == Channel.TipoCanal.TELEGRAM:
            tg_client = TelegramAPIClient(channel)
            try:
                tg_client.delete_webhook()
            except TelegramAPIError:
                pass
        channel.estado = Channel.EstadoConexion.DESCONECTADO
        channel.save(update_fields=["estado", "actualizado_en"])
        registrar_evento_seguridad(
            request,
            evento="CHANNEL_DISCONNECTED",
            detalle={"canal_id": channel.id, "tipo": channel.tipo},
        )
        return Response({"detail": "Canal desconectado correctamente.", "estado": channel.estado})

    @extend_schema(responses={200: dict}, tags=["Canales"])
    @action(detail=True, methods=["get"], url_path="webhook-info")
    def webhook_info(self, request, pk=None):
        channel = self.get_object()
        serializer = self.get_serializer(channel)
        return Response(
            {
                "canal_id": channel.id,
                "tipo": channel.tipo,
                "webhook_url": serializer.data["webhook_url"],
                "webhook_public_token": channel.webhook_public_token,
                "verify_token_masked": channel.verify_token_masked,
                "tiene_app_secret": bool(channel._app_secret_enc),
            }
        )


class OutboundCaptureViewSet(OrgScopedReadOnlyModelViewSet):
    org_model = OutboundCapture
    serializer_class = OutboundCaptureSerializer
    permission_classes = [IsAuthenticated, require_permission("canales:captura:ver")]

    def get_queryset(self):
        qs = super().get_queryset().select_related("canal")
        canal_id = self.request.query_params.get("canal")
        if canal_id:
            qs = qs.filter(canal_id=canal_id)
        modo = self.request.query_params.get("modo", "").strip()
        if modo:
            qs = qs.filter(modo=modo)
        estado = self.request.query_params.get("estado", "").strip()
        if estado:
            qs = qs.filter(estado=estado)
        destinatario = self.request.query_params.get("destinatario", "").strip()
        if destinatario:
            qs = qs.filter(destinatario__icontains=destinatario)
        return qs


class WebhookEventLogViewSet(OrgScopedReadOnlyModelViewSet):
    org_model = WebhookEventLog
    serializer_class = WebhookEventLogSerializer
    permission_classes = [IsAuthenticated, require_permission("canales:canal:ver")]

    def get_queryset(self):
        qs = super().get_queryset().select_related("canal")
        canal_id = self.request.query_params.get("canal")
        if canal_id:
            qs = qs.filter(canal_id=canal_id)
        proveedor = self.request.query_params.get("proveedor", "").strip()
        if proveedor:
            qs = qs.filter(proveedor=proveedor)
        firma_valida = self.request.query_params.get("firma_valida")
        if firma_valida in ("true", "false"):
            qs = qs.filter(firma_valida=(firma_valida == "true"))
        return qs


class MetaWebhookView(APIView):
    """Webhook unificado de Meta (WhatsApp Cloud API, Instagram DM/Comentarios, Messenger)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [WebhookRateThrottle]

    _META_TYPES = (
        Channel.TipoCanal.WHATSAPP_CLOUD,
        Channel.TipoCanal.INSTAGRAM,
        Channel.TipoCanal.MESSENGER,
    )

    def _legacy_single_org_allowed(self) -> bool:
        """Compatibilidad transitoria para canales legados sin token (solo 1 organización)."""
        if not getattr(settings, "META_WEBHOOK_ALLOW_LEGACY_SINGLE_ORG", False):
            return False
        return Organization.objects.count() <= 1

    def _find_channels_for_verify(self, webhook_token: str | None):
        qs = Channel.objects.unscoped().filter(
            activo=True,
            tipo__in=self._META_TYPES,
        ).select_related("organizacion")
        if webhook_token:
            qs = qs.filter(webhook_public_token=webhook_token)
        return qs

    @extend_schema(request=None, responses={200: OpenApiTypes.STR}, tags=["Webhooks"])
    def get(self, request, webhook_token: str | None = None):
        if not webhook_token:
            if not self._legacy_single_org_allowed():
                log_structured(
                    logger,
                    logging.WARNING,
                    "webhook.meta.missing_token_rejected",
                    method="GET",
                )
                return Response(
                    {
                        "detail": (
                            "La URL del webhook de Meta requiere el token público del canal "
                            "(/api/channels/webhooks/meta/<webhook_token>/)."
                        )
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )
            log_structured(
                logger,
                logging.WARNING,
                "webhook.meta.legacy_url_deprecated",
                method="GET",
            )

        mode = request.query_params.get("hub.mode", "")
        verify_token = request.query_params.get("hub.verify_token", "")
        challenge = request.query_params.get("hub.challenge", "")
        if mode != "subscribe" or not verify_token or not challenge:
            return Response(
                {"detail": "Parámetros de verificación de webhook inválidos."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        matched_channel = None
        for ch in self._find_channels_for_verify(webhook_token):
            stored = ch.verify_token
            if stored and hmac.compare_digest(stored, verify_token):
                matched_channel = ch
                break

        if not matched_channel:
            log_structured(
                logger,
                logging.WARNING,
                "webhook.meta.verify_failed",
                webhook_token=webhook_token or "",
            )
            return Response(
                {"detail": "Token de verificación inválido."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not matched_channel.organizacion.activo:
            log_structured(
                logger,
                logging.WARNING,
                "webhook.org_suspended",
                proveedor="meta",
                canal_id=matched_channel.id,
                organizacion_id=matched_channel.organizacion_id,
            )
            return Response(
                {"detail": "La organización de este canal se encuentra suspendida."},
                status=status.HTTP_403_FORBIDDEN,
            )

        log_structured(
            logger,
            logging.INFO,
            "webhook.meta.verified",
            canal_id=matched_channel.id,
            organizacion_id=matched_channel.organizacion_id,
        )
        return HttpResponse(challenge, content_type="text/plain", status=200)

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT},
        tags=["Webhooks"],
    )
    def post(self, request, webhook_token: str | None = None):
        if not webhook_token:
            if not self._legacy_single_org_allowed():
                log_structured(
                    logger,
                    logging.WARNING,
                    "webhook.meta.missing_token_rejected",
                    method="POST",
                )
                return Response(
                    {
                        "detail": (
                            "La URL del webhook de Meta requiere el token público del canal "
                            "(/api/channels/webhooks/meta/<webhook_token>/)."
                        )
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )
            log_structured(
                logger,
                logging.WARNING,
                "webhook.meta.legacy_url_deprecated",
                method="POST",
            )

        ok_size, body_len, limit = check_webhook_body_size(request)
        if not ok_size:
            log_structured(
                logger,
                logging.WARNING,
                "webhook.body_too_large",
                proveedor="meta",
                size_bytes=body_len,
                limit_bytes=limit,
            )
            return Response(
                {"detail": "El cuerpo del webhook excede el límite máximo permitido."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        raw_body = request.body or b""
        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return Response(
                {"detail": "El cuerpo del webhook no es un JSON válido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(payload, dict):
            return Response(
                {"detail": "El payload del webhook debe ser un objeto JSON."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Resolver canal objetivo
        channel = None
        if webhook_token:
            channel = (
                Channel.objects.unscoped()
                .filter(
                    webhook_public_token=webhook_token,
                    activo=True,
                    tipo__in=self._META_TYPES,
                )
                .select_related("organizacion", "departamento_default")
                .first()
            )
            if not channel:
                return Response({"detail": "Canal no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        else:
            identifiers = extract_meta_channel_identifiers(payload)
            for tipo, ext_id in identifiers:
                channel = (
                    Channel.objects.unscoped()
                    .filter(tipo=tipo, external_id=ext_id, activo=True)
                    .select_related("organizacion", "departamento_default")
                    .first()
                )
                if channel:
                    break
            if not channel:
                return Response(
                    {"detail": "No existe un canal activo configurado para este webhook."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        if not channel.organizacion.activo:
            log_structured(
                logger,
                logging.WARNING,
                "webhook.org_suspended",
                proveedor="meta",
                canal_id=channel.id,
                organizacion_id=channel.organizacion_id,
            )
            return Response(
                {"detail": "La organización de este canal se encuentra suspendida."},
                status=status.HTTP_403_FORBIDDEN,
            )

        with org_context(channel.organizacion):
            # Verificación obligatoria HMAC-SHA256 con compare_digest
            sig_header = request.META.get("HTTP_X_HUB_SIGNATURE_256", "")
            if not verify_meta_hmac_signature(raw_body, sig_header, channel.app_secret):
                WebhookEventLog.objects.create(
                    organizacion=channel.organizacion,
                    canal=channel,
                    proveedor="meta",
                    tipo_evento=str(payload.get("object") or "meta"),
                    firma_valida=False,
                    procesado=False,
                    error="Firma HMAC X-Hub-Signature-256 inválida o ausente.",
                    headers_resumen=_sanitize_headers(request),
                    payload=payload,
                )
                registrar_evento_seguridad(
                    request,
                    evento="WEBHOOK_SIGNATURE_INVALID",
                    organizacion=channel.organizacion,
                    exito=False,
                    detalle={"proveedor": "meta", "canal_id": channel.id},
                )
                log_structured(
                    logger,
                    logging.WARNING,
                    "webhook.signature_invalid",
                    proveedor="meta",
                    canal_id=channel.id,
                    organizacion_id=channel.organizacion_id,
                )
                return Response(
                    {"detail": "Firma HMAC del webhook inválida."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            log_entry = WebhookEventLog.objects.create(
                organizacion=channel.organizacion,
                canal=channel,
                proveedor="meta",
                tipo_evento=str(payload.get("object") or "meta"),
                firma_valida=True,
                procesado=False,
                headers_resumen=_sanitize_headers(request),
                payload=payload,
            )

            meta_webhook_recibido.send_robust(sender=MetaWebhookView, channel=channel, payload=payload)

            from apps.inbox.services import ingest_inbound_message, process_delivery_status

            inbound_events, status_events = parse_meta_webhook_payload(payload)
            ingested_ids: list[int] = []
            status_updates = 0

            for ev in inbound_events:
                target_channel = channel
                if not webhook_token and ev.channel_external_id and ev.channel_external_id != channel.external_id:
                    alt = Channel.objects.filter(
                        organizacion=channel.organizacion,
                        tipo=ev.channel_tipo,
                        external_id=ev.channel_external_id,
                        activo=True,
                    ).first()
                    if alt:
                        target_channel = alt
                msg = ingest_inbound_message(target_channel, ev)
                if msg is not None:
                    ingested_ids.append(msg.id)

            for st in status_events:
                if process_delivery_status(channel, st):
                    status_updates += 1

            now = timezone.now()
            channel.ultimo_webhook_en = now
            if channel.estado != Channel.EstadoConexion.CONECTADO:
                channel.estado = Channel.EstadoConexion.CONECTADO
            channel.save(update_fields=["ultimo_webhook_en", "estado", "actualizado_en"])

            log_entry.procesado = True
            log_entry.evento_externo_id = inbound_events[0].external_message_id if inbound_events else ""
            log_entry.save(update_fields=["procesado", "evento_externo_id"])

            log_structured(
                logger,
                logging.INFO,
                "webhook.processed",
                proveedor="meta",
                canal_id=channel.id,
                organizacion_id=channel.organizacion_id,
                ingested_count=len(ingested_ids),
                status_updates=status_updates,
            )
            return Response(
                {
                    "status": "ok",
                    "ingested": len(ingested_ids),
                    "message_ids": ingested_ids,
                    "status_updates": status_updates,
                }
            )


class EvolutionWebhookView(APIView):
    """Webhook de Evolution API v2 (WhatsApp Business QR) con verificación HMAC."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [WebhookRateThrottle]

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT},
        tags=["Webhooks"],
    )
    def post(self, request, webhook_token: str):
        ok_size, body_len, limit = check_webhook_body_size(request)
        if not ok_size:
            log_structured(
                logger,
                logging.WARNING,
                "webhook.body_too_large",
                proveedor="evolution",
                size_bytes=body_len,
                limit_bytes=limit,
            )
            return Response(
                {"detail": "El cuerpo del webhook excede el límite máximo permitido."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        channel = (
            Channel.objects.unscoped()
            .filter(
                webhook_public_token=webhook_token,
                tipo=Channel.TipoCanal.WHATSAPP_QR,
                activo=True,
            )
            .select_related("organizacion", "departamento_default")
            .first()
        )
        if not channel:
            return Response({"detail": "Canal Evolution no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if not channel.organizacion.activo:
            log_structured(
                logger,
                logging.WARNING,
                "webhook.org_suspended",
                proveedor="evolution",
                canal_id=channel.id,
                organizacion_id=channel.organizacion_id,
            )
            return Response(
                {"detail": "La organización de este canal se encuentra suspendida."},
                status=status.HTTP_403_FORBIDDEN,
            )

        raw_body = request.body or b""
        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return Response(
                {"detail": "El cuerpo del webhook no es un JSON válido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with org_context(channel.organizacion):
            # Verificación obligatoria HMAC-SHA256 con compare_digest
            sig_header = request.META.get("HTTP_X_HUB_SIGNATURE_256", "")
            secret_header = request.META.get("HTTP_X_WEBHOOK_SECRET", "")
            secret_ok = bool(secret_header) and hmac.compare_digest(
                secret_header, evolution_webhook_secret(channel)
            )
            if not secret_ok and not verify_meta_hmac_signature(raw_body, sig_header, channel.app_secret):
                WebhookEventLog.objects.create(
                    organizacion=channel.organizacion,
                    canal=channel,
                    proveedor="evolution",
                    tipo_evento=str(payload.get("event") or "evolution"),
                    firma_valida=False,
                    procesado=False,
                    error="Firma HMAC X-Hub-Signature-256 inválida o ausente.",
                    headers_resumen=_sanitize_headers(request),
                    payload=payload if isinstance(payload, dict) else {},
                )
                registrar_evento_seguridad(
                    request,
                    evento="WEBHOOK_SIGNATURE_INVALID",
                    organizacion=channel.organizacion,
                    exito=False,
                    detalle={"proveedor": "evolution", "canal_id": channel.id},
                )
                log_structured(
                    logger,
                    logging.WARNING,
                    "webhook.signature_invalid",
                    proveedor="evolution",
                    canal_id=channel.id,
                    organizacion_id=channel.organizacion_id,
                )
                return Response(
                    {"detail": "Firma HMAC del webhook inválida."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            log_entry = WebhookEventLog.objects.create(
                organizacion=channel.organizacion,
                canal=channel,
                proveedor="evolution",
                tipo_evento=str(payload.get("event") or "evolution"),
                firma_valida=True,
                procesado=False,
                headers_resumen=_sanitize_headers(request),
                payload=payload,
            )

            from apps.inbox.services import ingest_inbound_message, process_delivery_status

            inbound_events, status_events, new_state = parse_evolution_webhook_payload(channel, payload)
            ingested_ids: list[int] = []
            status_updates = 0

            for ev in inbound_events:
                msg = ingest_inbound_message(channel, ev)
                if msg is not None:
                    ingested_ids.append(msg.id)

            for st in status_events:
                if process_delivery_status(channel, st):
                    status_updates += 1

            update_fields = ["ultimo_webhook_en", "actualizado_en"]
            channel.ultimo_webhook_en = timezone.now()
            if new_state:
                channel.estado = new_state
                update_fields.append("estado")
            channel.save(update_fields=update_fields)

            log_entry.procesado = True
            log_entry.evento_externo_id = inbound_events[0].external_message_id if inbound_events else ""
            log_entry.save(update_fields=["procesado", "evento_externo_id"])

            log_structured(
                logger,
                logging.INFO,
                "webhook.processed",
                proveedor="evolution",
                canal_id=channel.id,
                organizacion_id=channel.organizacion_id,
                ingested_count=len(ingested_ids),
                status_updates=status_updates,
                connection_state=new_state or channel.estado,
            )
            return Response(
                {
                    "status": "ok",
                    "ingested": len(ingested_ids),
                    "message_ids": ingested_ids,
                    "status_updates": status_updates,
                    "estado": channel.estado,
                }
            )


class WebchatWebhookView(APIView):
    """Endpoint público del widget Chat Web para enviar y consultar mensajes de una sesión."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [WebchatRateThrottle]

    @extend_schema(request=WebchatInboundSerializer, responses={201: dict}, tags=["Webhooks"])
    def post(self, request, webhook_token: str):
        ok_size, body_len, limit = check_webhook_body_size(request)
        if not ok_size:
            return Response(
                {"detail": "El cuerpo del mensaje excede el límite máximo permitido."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        channel = (
            Channel.objects.unscoped()
            .filter(
                webhook_public_token=webhook_token,
                tipo=Channel.TipoCanal.WEBCHAT,
                activo=True,
            )
            .select_related("organizacion", "departamento_default")
            .first()
        )
        if not channel:
            return Response({"detail": "Canal WebChat no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if not channel.organizacion.activo:
            return Response(
                {"detail": "La organización de este canal se encuentra suspendida."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = WebchatInboundSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.inbox.services import ingest_inbound_message

        with org_context(channel.organizacion):
            event = NormalizedInboundEvent(
                channel_tipo=Channel.TipoCanal.WEBCHAT,
                channel_external_id=channel.external_id,
                sender_external_id=data["session_id"].strip(),
                sender_name=data.get("nombre", "").strip(),
                message_type="text",
                content=data["contenido"],
                metadata=data.get("metadata") or {},
            )
            msg = ingest_inbound_message(channel, event)
            channel.ultimo_webhook_en = timezone.now()
            channel.save(update_fields=["ultimo_webhook_en", "actualizado_en"])

            return Response(
                {
                    "status": "ok",
                    "conversacion_id": msg.conversacion_id if msg else None,
                    "mensaje_id": msg.id if msg else None,
                },
                status=status.HTTP_201_CREATED,
            )

    @extend_schema(responses={200: OpenApiTypes.OBJECT}, tags=["Webhooks"])
    def get(self, request, webhook_token: str):
        session_id = request.query_params.get("session_id", "").strip()
        if not session_id:
            return Response(
                {"detail": "Debes indicar el parámetro session_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        channel = (
            Channel.objects.unscoped()
            .filter(
                webhook_public_token=webhook_token,
                tipo=Channel.TipoCanal.WEBCHAT,
                activo=True,
            )
            .select_related("organizacion")
            .first()
        )
        if not channel:
            return Response({"detail": "Canal WebChat no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if not channel.organizacion.activo:
            return Response(
                {"detail": "La organización de este canal se encuentra suspendida."},
                status=status.HTTP_403_FORBIDDEN,
            )

        from apps.inbox.models import Conversation, Message

        with org_context(channel.organizacion):
            conv = (
                Conversation.objects.filter(
                    organizacion=channel.organizacion,
                    canal=channel,
                    contacto_external_id=session_id,
                )
                .order_by("-id")
                .first()
            )
            if not conv:
                return Response({"conversacion_id": None, "mensajes": []})

            msgs = (
                Message.objects.filter(conversacion=conv)
                .exclude(direccion=Message.Direccion.SISTEMA)
                .order_by("creado_en")[:100]
            )
            return Response(
                {
                    "conversacion_id": conv.id,
                    "mensajes": [
                        {
                            "id": m.id,
                            "direccion": m.direccion,
                            "tipo": m.tipo,
                            "contenido": m.contenido,
                            "es_bot": m.es_bot,
                            "creado_en": m.creado_en.isoformat(),
                        }
                        for m in msgs
                    ],
                }
            )


class TelegramWebhookView(APIView):
    """Webhook de Telegram Bot API con validación obligatoria de X-Telegram-Bot-Api-Secret-Token."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [WebhookRateThrottle]

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT},
        tags=["Webhooks"],
    )
    def post(self, request, webhook_token: str):
        ok_size, body_len, limit = check_webhook_body_size(request)
        if not ok_size:
            log_structured(
                logger,
                logging.WARNING,
                "webhook.body_too_large",
                proveedor="telegram",
                size_bytes=body_len,
                limit_bytes=limit,
            )
            return Response(
                {"detail": "El cuerpo del webhook excede el límite máximo permitido."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        channel = (
            Channel.objects.unscoped()
            .filter(
                webhook_public_token=webhook_token,
                tipo=Channel.TipoCanal.TELEGRAM,
                activo=True,
            )
            .select_related("organizacion", "departamento_default")
            .first()
        )
        if not channel:
            return Response({"detail": "Canal Telegram no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        if not channel.organizacion.activo:
            log_structured(
                logger,
                logging.WARNING,
                "webhook.org_suspended",
                proveedor="telegram",
                canal_id=channel.id,
                organizacion_id=channel.organizacion_id,
            )
            return Response(
                {"detail": "La organización de este canal se encuentra suspendida."},
                status=status.HTTP_403_FORBIDDEN,
            )

        raw_body = request.body or b""
        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return Response(
                {"detail": "El cuerpo del webhook no es un JSON válido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(payload, dict):
            return Response(
                {"detail": "El payload del webhook debe ser un objeto JSON."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with org_context(channel.organizacion):
            secret_header = request.META.get("HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN", "")
            if not verify_telegram_secret_token(secret_header, channel.app_secret):
                WebhookEventLog.objects.create(
                    organizacion=channel.organizacion,
                    canal=channel,
                    proveedor="telegram",
                    tipo_evento="telegram_update",
                    firma_valida=False,
                    procesado=False,
                    error="Cabecera X-Telegram-Bot-Api-Secret-Token inválida o ausente.",
                    headers_resumen=_sanitize_headers(request),
                    payload=payload,
                )
                registrar_evento_seguridad(
                    request,
                    evento="WEBHOOK_SIGNATURE_INVALID",
                    organizacion=channel.organizacion,
                    exito=False,
                    detalle={"proveedor": "telegram", "canal_id": channel.id},
                )
                log_structured(
                    logger,
                    logging.WARNING,
                    "webhook.signature_invalid",
                    proveedor="telegram",
                    canal_id=channel.id,
                    organizacion_id=channel.organizacion_id,
                )
                return Response(
                    {"detail": "Secret token del webhook de Telegram inválido."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            log_entry = WebhookEventLog.objects.create(
                organizacion=channel.organizacion,
                canal=channel,
                proveedor="telegram",
                evento_externo_id=str(payload.get("update_id") or ""),
                tipo_evento="telegram_update",
                firma_valida=True,
                procesado=False,
                headers_resumen=_sanitize_headers(request),
                payload=payload,
            )

            from apps.inbox.services import ingest_inbound_message

            events = parse_telegram_update(channel, payload)
            ingested_ids: list[int] = []
            for ev in events:
                msg = ingest_inbound_message(channel, ev)
                if msg is not None:
                    ingested_ids.append(msg.id)

            channel.ultimo_webhook_en = timezone.now()
            if channel.estado != Channel.EstadoConexion.CONECTADO:
                channel.estado = Channel.EstadoConexion.CONECTADO
            channel.save(update_fields=["ultimo_webhook_en", "estado", "actualizado_en"])

            log_entry.procesado = True
            log_entry.save(update_fields=["procesado"])

            log_structured(
                logger,
                logging.INFO,
                "webhook.processed",
                proveedor="telegram",
                canal_id=channel.id,
                organizacion_id=channel.organizacion_id,
                ingested_count=len(ingested_ids),
            )
            return Response(
                {
                    "status": "ok",
                    "ingested": len(ingested_ids),
                    "message_ids": ingested_ids,
                }
            )


class EmailAccountViewSet(OrgScopedModelViewSet):
    """Gestión de cuentas de correo electrónico (IMAP/SMTP, Gmail OAuth y Microsoft Graph)."""

    org_model = EmailAccount
    serializer_class = EmailAccountSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "canales:correo:ver",
        "retrieve": "canales:correo:ver",
        "create": "canales:correo:gestionar",
        "update": "canales:correo:gestionar",
        "partial_update": "canales:correo:gestionar",
        "destroy": "canales:correo:gestionar",
        "probar": "canales:correo:gestionar",
        "sincronizar": "canales:correo:gestionar",
        "oauth_iniciar": "canales:correo:gestionar",
        "oauth_callback": "canales:correo:gestionar",
    }

    def get_queryset(self):
        qs = super().get_queryset().select_related("canal", "canal__departamento_default")
        proveedor = self.request.query_params.get("proveedor", "").strip()
        if proveedor:
            qs = qs.filter(proveedor=proveedor)
        estado = self.request.query_params.get("estado", "").strip()
        if estado:
            qs = qs.filter(estado=estado)
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(direccion_correo__icontains=search)
                | Q(nombre_remitente__icontains=search)
                | Q(canal__nombre__icontains=search)
            )
        return qs

    def perform_create(self, serializer):
        account = serializer.save(organizacion=self.get_organizacion())
        registrar_evento_seguridad(
            self.request,
            evento="EMAIL_ACCOUNT_CREATED",
            detalle={
                "email_account_id": account.id,
                "canal_id": account.canal_id,
                "proveedor": account.proveedor,
                "direccion_correo": account.direccion_correo,
            },
        )

    def perform_update(self, serializer):
        account = serializer.save()
        registrar_evento_seguridad(
            self.request,
            evento="EMAIL_ACCOUNT_UPDATED",
            detalle={
                "email_account_id": account.id,
                "proveedor": account.proveedor,
                "direccion_correo": account.direccion_correo,
            },
        )

    def destroy(self, request, *args, **kwargs):
        account = self.get_object()
        acc_id, correo, canal = account.id, account.direccion_correo, account.canal
        response = super().destroy(request, *args, **kwargs)
        canal.activo = False
        canal.estado = Channel.EstadoConexion.DESCONECTADO
        canal.save(update_fields=["activo", "estado", "actualizado_en"])
        registrar_evento_seguridad(
            request,
            evento="EMAIL_ACCOUNT_DELETED",
            detalle={"email_account_id": acc_id, "direccion_correo": correo},
        )
        return response

    @extend_schema(request=None, responses=ChannelTestResponseSerializer, tags=["Correo"])
    @action(detail=True, methods=["post"], throttle_classes=[EmailTestRateThrottle])
    def probar(self, request, pk=None):
        account = self.get_object()
        res = test_email_account_connection(account)
        registrar_evento_seguridad(
            request,
            evento="EMAIL_ACCOUNT_TESTED",
            exito=bool(res.get("ok")),
            detalle={"email_account_id": account.id, "proveedor": account.proveedor},
        )
        return Response(
            res,
            status=status.HTTP_200_OK if res.get("ok") else status.HTTP_400_BAD_REQUEST,
        )

    @extend_schema(request=None, responses=EmailSyncResponseSerializer, tags=["Correo"])
    @action(detail=True, methods=["post"])
    def sincronizar(self, request, pk=None):
        account = self.get_object()
        res = sync_email_account(account)
        return Response(
            res,
            status=status.HTTP_200_OK if res.get("ok") else status.HTTP_502_BAD_GATEWAY,
        )

    @extend_schema(
        request=EmailOAuthStartRequestSerializer,
        responses=EmailOAuthStartResponseSerializer,
        tags=["Correo"],
    )
    @action(detail=True, methods=["post"], url_path="oauth/iniciar")
    def oauth_iniciar(self, request, pk=None):
        account = self.get_object()
        serializer = EmailOAuthStartRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        redirect_uri = serializer.validated_data.get("redirect_uri") or request.build_absolute_uri(
            f"/api/channels/correo/cuentas/{account.id}/oauth/callback/"
        )
        try:
            data = build_oauth_authorize_url(account, redirect_uri=redirect_uri)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        registrar_evento_seguridad(
            request,
            evento="EMAIL_OAUTH_STARTED",
            detalle={"email_account_id": account.id, "proveedor": account.proveedor},
        )
        return Response(data)

    @extend_schema(
        request=EmailOAuthCallbackRequestSerializer,
        responses=EmailOAuthCallbackResponseSerializer,
        tags=["Correo"],
    )
    @action(detail=True, methods=["post"], url_path="oauth/callback")
    def oauth_callback(self, request, pk=None):
        account = self.get_object()
        serializer = EmailOAuthCallbackRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vd = serializer.validated_data
        redirect_uri = vd.get("redirect_uri") or request.build_absolute_uri(
            f"/api/channels/correo/cuentas/{account.id}/oauth/callback/"
        )
        try:
            data = complete_oauth_callback(
                account,
                code=vd["code"],
                state=vd["state"],
                redirect_uri=redirect_uri,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response(
                {"detail": f"Error al completar autorización OAuth: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        registrar_evento_seguridad(
            request,
            evento="EMAIL_OAUTH_COMPLETED",
            detalle={"email_account_id": account.id, "proveedor": account.proveedor},
        )
        return Response(data)


class EmailTemplateViewSet(OrgScopedModelViewSet):
    """CRUD de plantillas de correo electrónico con variables ({{nombre}}) y firma por área."""

    org_model = EmailTemplate
    serializer_class = EmailTemplateSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "canales:correo:ver",
        "retrieve": "canales:correo:ver",
        "render": "canales:correo:ver",
        "create": "canales:correo:gestionar",
        "update": "canales:correo:gestionar",
        "partial_update": "canales:correo:gestionar",
        "destroy": "canales:correo:gestionar",
    }

    def get_queryset(self):
        qs = super().get_queryset().select_related("departamento")
        departamento_id = self.request.query_params.get("departamento")
        if departamento_id:
            qs = qs.filter(departamento_id=departamento_id)
        activo = self.request.query_params.get("activo")
        if activo in ("true", "false"):
            qs = qs.filter(activo=(activo == "true"))
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(nombre__icontains=search) | Q(asunto__icontains=search))
        return qs

    @extend_schema(
        request=EmailTemplateRenderRequestSerializer,
        responses=EmailTemplateRenderResponseSerializer,
        tags=["Correo"],
    )
    @action(detail=True, methods=["post"])
    def render(self, request, pk=None):
        template = self.get_object()
        serializer = EmailTemplateRenderRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vd = serializer.validated_data

        context: dict[str, str] = {
            "organizacion": request.user.organizacion.nombre,
            "asesor": request.user.nombre_completo or request.user.email,
        }
        conv_id = vd.get("conversacion_id")
        if conv_id:
            from apps.inbox.models import Conversation

            conv = Conversation.objects.filter(
                id=conv_id, organizacion_id=request.user.organizacion_id
            ).first()
            if conv:
                context["nombre"] = conv.contacto_nombre or conv.contacto_external_id
                context["correo"] = conv.contacto_external_id
                context["asunto"] = conv.asunto
        for k, v in (vd.get("variables") or {}).items():
            context[str(k)] = str(v)

        return Response(render_email_template(template, context))


class EmailUnsubscribeView(APIView):
    """Endpoint público de baja de un clic (List-Unsubscribe / RFC 8058) para Habeas Data."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [WebhookRateThrottle]

    def _handle(self, request, token: str):
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        ip = xff.split(",")[0].strip() if xff else request.META.get("REMOTE_ADDR")
        res = process_email_unsubscribe(
            token,
            ip=ip or None,
            evidencia=f"List-Unsubscribe ({request.method})",
        )
        if not res:
            return Response(
                {"detail": "El enlace de baja no es válido o ha sido alterado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {
                "ok": True,
                "correo": res["correo"],
                "habeas_data_estado": res["habeas_data_estado"],
                "detail": "Tu dirección ha sido dada de baja correctamente. No recibirás más campañas ni respuestas automáticas.",
            }
        )

    @extend_schema(responses=UnsubscribeResponseSerializer, tags=["Correo"])
    def get(self, request, token: str):
        return self._handle(request, token)

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses=UnsubscribeResponseSerializer,
        tags=["Correo"],
    )
    def post(self, request, token: str):
        return self._handle(request, token)


class EmailPushWebhookView(APIView):
    """Webhook push para notificaciones de Gmail Pub/Sub y Microsoft Graph."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [WebhookRateThrottle]

    def _resolve_channel(self, webhook_token: str) -> tuple[Channel | None, Response | None]:
        channel = (
            Channel.objects.unscoped()
            .filter(
                webhook_public_token=webhook_token,
                tipo=Channel.TipoCanal.EMAIL,
                activo=True,
            )
            .select_related("organizacion")
            .first()
        )
        if not channel:
            return None, Response(
                {"detail": "Canal de correo no encontrado."}, status=status.HTTP_404_NOT_FOUND
            )
        if not channel.organizacion.activo:
            return None, Response(
                {"detail": "La organización de este canal se encuentra suspendida."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return channel, None

    def _verify_push_secret(self, request, channel: Channel, raw_body: bytes, payload: dict) -> bool:
        expected = channel.app_secret or channel.verify_token
        if not expected:
            return False
        # 1. HMAC-SHA256
        sig_header = request.META.get("HTTP_X_HUB_SIGNATURE_256", "")
        if sig_header and verify_meta_hmac_signature(raw_body, sig_header, expected):
            return True
        # 2. Cabecera X-Webhook-Secret o parámetro ?token= (Pub/Sub push)
        header_secret = request.META.get("HTTP_X_WEBHOOK_SECRET", "")
        if header_secret and hmac.compare_digest(header_secret, expected):
            return True
        query_token = (request.query_params.get("token") or "").strip()
        if query_token and hmac.compare_digest(query_token, expected):
            return True
        # 3. Microsoft Graph `value[*].clientState`
        values = payload.get("value")
        if isinstance(values, list) and values:
            states = [str(item.get("clientState") or "") for item in values if isinstance(item, dict)]
            if states and all(s and hmac.compare_digest(s, expected) for s in states):
                return True
        return False

    @extend_schema(responses={200: OpenApiTypes.STR}, tags=["Webhooks"])
    def get(self, request, webhook_token: str):
        _channel, err = self._resolve_channel(webhook_token)
        if err:
            return err
        # Handshake de validación de Microsoft Graph
        validation_token = request.query_params.get("validationToken", "")
        if validation_token:
            return HttpResponse(validation_token, content_type="text/plain", status=200)
        return Response({"status": "ok"})

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT},
        tags=["Webhooks"],
    )
    def post(self, request, webhook_token: str):
        channel, err = self._resolve_channel(webhook_token)
        if err:
            return err

        validation_token = request.query_params.get("validationToken", "")
        if validation_token:
            return HttpResponse(validation_token, content_type="text/plain", status=200)

        ok_size, _body_len, _limit = check_webhook_body_size(request)
        if not ok_size:
            return Response(
                {"detail": "El cuerpo del webhook excede el límite máximo permitido."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        with org_context(channel.organizacion):
            account = EmailAccount.objects.filter(canal=channel, activo=True).first()
            if not account:
                return Response(
                    {"detail": "Cuenta de correo inactiva."}, status=status.HTTP_404_NOT_FOUND
                )

            raw_body = request.body or b""
            try:
                payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                payload = {}
            if not isinstance(payload, dict):
                payload = {}

            if not self._verify_push_secret(request, channel, raw_body, payload):
                WebhookEventLog.objects.create(
                    organizacion=channel.organizacion,
                    canal=channel,
                    proveedor=account.proveedor,
                    tipo_evento="email_push",
                    firma_valida=False,
                    procesado=False,
                    error="Secreto o firma del webhook de correo inválida o ausente.",
                    headers_resumen=_sanitize_headers(request),
                    payload=payload,
                )
                registrar_evento_seguridad(
                    request,
                    evento="WEBHOOK_SIGNATURE_INVALID",
                    organizacion=channel.organizacion,
                    exito=False,
                    detalle={"proveedor": account.proveedor, "canal_id": channel.id},
                )
                return Response(
                    {"detail": "Firma o secreto del webhook de correo inválido."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            WebhookEventLog.objects.create(
                organizacion=channel.organizacion,
                canal=channel,
                proveedor=account.proveedor,
                tipo_evento="email_push",
                firma_valida=True,
                procesado=True,
                headers_resumen=_sanitize_headers(request),
                payload=payload,
            )
            encolar_sincronizacion_correo(account.id)
            return Response({"status": "ok", "queued": True})
