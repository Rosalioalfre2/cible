import os
import uuid
from dataclasses import dataclass, field

import httpx
from django.conf import settings

from apps.channels.models import Channel, OutboundCapture

DEFAULT_META_GRAPH_URL = "https://graph.facebook.com"
DEFAULT_META_GRAPH_VERSION = "v21.0"


@dataclass
class OutboundResult:
    success: bool
    captured: bool
    external_message_id: str = ""
    capture_id: int | None = None
    error: str = ""
    raw_response: dict = field(default_factory=dict)


class BaseChannelAdapter:
    """Adaptador base para envío saliente de mensajes por canal."""

    def __init__(self, channel: Channel):
        self.channel = channel

    def build_request(
        self,
        *,
        recipient: str,
        message_type: str,
        content: str,
        media_url: str = "",
        metadata: dict | None = None,
    ) -> tuple[str, dict, dict]:
        """Devuelve `(endpoint_url, headers, json_payload)`."""
        raise NotImplementedError

    def extract_external_message_id(self, response_data: dict) -> str:
        return str(response_data.get("id") or "")


class WhatsAppCloudAdapter(BaseChannelAdapter):
    def build_request(
        self,
        *,
        recipient: str,
        message_type: str,
        content: str,
        media_url: str = "",
        metadata: dict | None = None,
    ) -> tuple[str, dict, dict]:
        meta = metadata or {}
        cfg = self.channel.configuracion or {}
        base_url = (self.channel.api_base_url or DEFAULT_META_GRAPH_URL).rstrip("/")
        version = cfg.get("graph_api_version") or DEFAULT_META_GRAPH_VERSION
        endpoint = f"{base_url}/{version}/{self.channel.external_id}/messages"
        headers = {
            "Authorization": f"Bearer {self.channel.access_token}",
            "Content-Type": "application/json",
        }

        payload: dict = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
        }

        if message_type == "template":
            payload["type"] = "template"
            payload["template"] = {
                "name": meta.get("template_name") or content,
                "language": {"code": meta.get("language_code") or "es"},
                "components": meta.get("components") or [],
            }
        elif message_type == "interactive":
            payload["type"] = "interactive"
            payload["interactive"] = meta.get("interactive") or {
                "type": "button",
                "body": {"text": content},
                "action": {"buttons": meta.get("buttons") or []},
            }
        elif message_type in ("image", "audio", "video", "document"):
            payload["type"] = message_type
            media_obj: dict = {"link": media_url}
            if content and message_type in ("image", "video", "document"):
                media_obj["caption"] = content
            if message_type == "document" and meta.get("filename"):
                media_obj["filename"] = meta["filename"]
            payload[message_type] = media_obj
        else:
            payload["type"] = "text"
            payload["text"] = {
                "preview_url": bool(meta.get("preview_url", False)),
                "body": content,
            }

        return endpoint, headers, payload

    def extract_external_message_id(self, response_data: dict) -> str:
        messages = response_data.get("messages") or []
        if messages and isinstance(messages[0], dict):
            return str(messages[0].get("id") or "")
        return ""


class EvolutionQRAdapter(BaseChannelAdapter):
    def build_request(
        self,
        *,
        recipient: str,
        message_type: str,
        content: str,
        media_url: str = "",
        metadata: dict | None = None,
    ) -> tuple[str, dict, dict]:
        meta = metadata or {}
        base_url = (
            self.channel.api_base_url or os.getenv("EVOLUTION_API_URL", "http://evolution:8080")
        ).rstrip("/")
        api_key = self.channel.access_token or os.getenv("EVOLUTION_API_KEY", "")
        canonical = self.channel.shared_evolution_instance_name
        instance = canonical if self.channel.uses_shared_evolution else (self.channel.external_id or canonical)
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["apikey"] = api_key

        if message_type in ("image", "audio", "video", "document") and media_url:
            endpoint = f"{base_url}/message/sendMedia/{instance}"
            payload = {
                "number": recipient,
                "mediatype": message_type,
                "media": media_url,
                "caption": content,
                "fileName": meta.get("filename") or "",
            }
        else:
            endpoint = f"{base_url}/message/sendText/{instance}"
            payload = {
                "number": recipient,
                "text": content,
            }
        return endpoint, headers, payload

    def extract_external_message_id(self, response_data: dict) -> str:
        key = response_data.get("key") or {}
        return str(key.get("id") or response_data.get("id") or "")


class InstagramAdapter(BaseChannelAdapter):
    def build_request(
        self,
        *,
        recipient: str,
        message_type: str,
        content: str,
        media_url: str = "",
        metadata: dict | None = None,
    ) -> tuple[str, dict, dict]:
        meta = metadata or {}
        cfg = self.channel.configuracion or {}
        base_url = (self.channel.api_base_url or DEFAULT_META_GRAPH_URL).rstrip("/")
        version = cfg.get("graph_api_version") or DEFAULT_META_GRAPH_VERSION
        headers = {
            "Authorization": f"Bearer {self.channel.access_token}",
            "Content-Type": "application/json",
        }

        if message_type == "comment" or meta.get("reply_to_comment_id"):
            comment_id = meta.get("reply_to_comment_id") or recipient
            endpoint = f"{base_url}/{version}/{comment_id}/replies"
            return endpoint, headers, {"message": content}

        endpoint = f"{base_url}/{version}/{self.channel.external_id}/messages"
        if message_type in ("image", "audio", "video") and media_url:
            msg_payload: dict = {
                "attachment": {"type": message_type, "payload": {"url": media_url}}
            }
        else:
            msg_payload = {"text": content}

        payload = {"recipient": {"id": recipient}, "message": msg_payload}
        return endpoint, headers, payload

    def extract_external_message_id(self, response_data: dict) -> str:
        return str(response_data.get("message_id") or response_data.get("id") or "")


class MessengerAdapter(BaseChannelAdapter):
    def build_request(
        self,
        *,
        recipient: str,
        message_type: str,
        content: str,
        media_url: str = "",
        metadata: dict | None = None,
    ) -> tuple[str, dict, dict]:
        meta = metadata or {}
        cfg = self.channel.configuracion or {}
        base_url = (self.channel.api_base_url or DEFAULT_META_GRAPH_URL).rstrip("/")
        version = cfg.get("graph_api_version") or DEFAULT_META_GRAPH_VERSION
        headers = {
            "Authorization": f"Bearer {self.channel.access_token}",
            "Content-Type": "application/json",
        }

        if message_type == "comment" or meta.get("reply_to_comment_id"):
            comment_id = meta.get("reply_to_comment_id") or recipient
            endpoint = f"{base_url}/{version}/{comment_id}/comments"
            return endpoint, headers, {"message": content}

        endpoint = f"{base_url}/{version}/{self.channel.external_id}/messages"
        if message_type in ("image", "audio", "video", "document") and media_url:
            att_type = "file" if message_type == "document" else message_type
            msg_payload: dict = {
                "attachment": {"type": att_type, "payload": {"url": media_url, "is_reusable": True}}
            }
        else:
            msg_payload = {"text": content}

        payload = {
            "messaging_type": meta.get("messaging_type") or "RESPONSE",
            "recipient": {"id": recipient},
            "message": msg_payload,
        }
        return endpoint, headers, payload

    def extract_external_message_id(self, response_data: dict) -> str:
        return str(response_data.get("message_id") or response_data.get("id") or "")


class WebChatAdapter(BaseChannelAdapter):
    def build_request(
        self,
        *,
        recipient: str,
        message_type: str,
        content: str,
        media_url: str = "",
        metadata: dict | None = None,
    ) -> tuple[str, dict, dict]:
        endpoint = f"sse://webchat/{self.channel.webhook_public_token}/{recipient}"
        payload = {
            "session_id": recipient,
            "type": message_type,
            "content": content,
            "media_url": media_url,
            "metadata": metadata or {},
        }
        return endpoint, {}, payload


class TelegramAdapter(BaseChannelAdapter):
    def build_request(
        self,
        *,
        recipient: str,
        message_type: str,
        content: str,
        media_url: str = "",
        metadata: dict | None = None,
    ) -> tuple[str, dict, dict]:
        from apps.channels.telegram import DEFAULT_TELEGRAM_API_URL

        meta = metadata or {}
        base_url = (self.channel.api_base_url or DEFAULT_TELEGRAM_API_URL).rstrip("/")
        bot_token = self.channel.access_token
        headers = {"Content-Type": "application/json"}

        if message_type == "image" and media_url:
            endpoint = f"{base_url}/bot{bot_token}/sendPhoto"
            payload: dict = {"chat_id": recipient, "photo": media_url}
            if content:
                payload["caption"] = content
        elif message_type == "document" and media_url:
            endpoint = f"{base_url}/bot{bot_token}/sendDocument"
            payload = {"chat_id": recipient, "document": media_url}
            if content:
                payload["caption"] = content
        elif message_type == "audio" and media_url:
            endpoint = f"{base_url}/bot{bot_token}/sendAudio"
            payload = {"chat_id": recipient, "audio": media_url}
            if content:
                payload["caption"] = content
        elif message_type == "video" and media_url:
            endpoint = f"{base_url}/bot{bot_token}/sendVideo"
            payload = {"chat_id": recipient, "video": media_url}
            if content:
                payload["caption"] = content
        else:
            endpoint = f"{base_url}/bot{bot_token}/sendMessage"
            payload = {"chat_id": recipient, "text": content}
            if meta.get("parse_mode"):
                payload["parse_mode"] = meta["parse_mode"]
            if meta.get("reply_to_message_id"):
                payload["reply_to_message_id"] = meta["reply_to_message_id"]

        return endpoint, headers, payload

    def extract_external_message_id(self, response_data: dict) -> str:
        result = response_data.get("result") or {}
        if isinstance(result, dict) and result.get("message_id") is not None:
            chat_id = (result.get("chat") or {}).get("id")
            if chat_id is not None:
                return f"tg_{chat_id}_{result['message_id']}"
            return str(result["message_id"])
        return str(response_data.get("id") or "")


class EmailAdapter(BaseChannelAdapter):
    def build_request(
        self,
        *,
        recipient: str,
        message_type: str,
        content: str,
        media_url: str = "",
        metadata: dict | None = None,
    ) -> tuple[str, dict, dict]:
        meta = metadata or {}
        endpoint = f"email://{self.channel.external_id or self.channel.id}"
        payload = {
            "to": recipient,
            "subject": meta.get("subject") or "",
            "cc": meta.get("cc") or [],
            "bcc": meta.get("bcc") or [],
            "body": content,
            "media_url": media_url,
        }
        return endpoint, {}, payload


_ADAPTER_MAP: dict[str, type[BaseChannelAdapter]] = {
    Channel.TipoCanal.WHATSAPP_CLOUD: WhatsAppCloudAdapter,
    Channel.TipoCanal.WHATSAPP_QR: EvolutionQRAdapter,
    Channel.TipoCanal.INSTAGRAM: InstagramAdapter,
    Channel.TipoCanal.MESSENGER: MessengerAdapter,
    Channel.TipoCanal.WEBCHAT: WebChatAdapter,
    Channel.TipoCanal.TELEGRAM: TelegramAdapter,
    Channel.TipoCanal.EMAIL: EmailAdapter,
}


def get_channel_adapter(channel: Channel) -> BaseChannelAdapter:
    adapter_cls = _ADAPTER_MAP.get(channel.tipo)
    if not adapter_cls:
        raise ValueError(f"Tipo de canal no soportado: {channel.tipo}")
    return adapter_cls(channel)


def send_outbound_message(
    *,
    channel: Channel,
    recipient: str,
    message_type: str,
    content: str,
    media_url: str = "",
    metadata: dict | None = None,
    conversacion_id: int | None = None,
    mensaje_id: int | None = None,
    http_client: httpx.Client | None = None,
) -> OutboundResult:
    """Envía un mensaje saliente usando el adaptador del canal.

    En modo seguro (`OUTBOUND_MODE=captura`), NO realiza llamadas HTTP externas y persiste
    el intento completo en `OutboundCapture`.
    """
    if channel.tipo == Channel.TipoCanal.EMAIL:
        from apps.channels.email import send_email_outbound

        return send_email_outbound(
            channel=channel,
            recipient=recipient,
            message_type=message_type,
            content=content,
            media_url=media_url,
            metadata=metadata,
            conversacion_id=conversacion_id,
            mensaje_id=mensaje_id,
            http_client=http_client,
        )

    adapter = get_channel_adapter(channel)
    endpoint, headers, payload = adapter.build_request(
        recipient=recipient,
        message_type=message_type,
        content=content,
        media_url=media_url,
        metadata=metadata,
    )
    safe_endpoint = endpoint
    if channel.tipo == Channel.TipoCanal.TELEGRAM:
        from apps.channels.telegram import redact_telegram_token

        safe_endpoint = redact_telegram_token(endpoint)

    is_live = settings.OUTBOUND_MODE == "live"
    is_webchat = channel.tipo == Channel.TipoCanal.WEBCHAT

    # Modo captura (desarrollo/staging) o WebChat local
    if not is_live or is_webchat:
        sim_id = f"cap_{channel.tipo}_{uuid.uuid4().hex[:12]}"
        sim_response = {
            "captured": not is_live,
            "delivered_local": is_webchat,
            "mode": settings.OUTBOUND_MODE,
            "external_message_id": sim_id,
        }
        capture = OutboundCapture.objects.create(
            organizacion=channel.organizacion,
            canal=channel,
            modo=OutboundCapture.Modo.CAPTURA if not is_live else OutboundCapture.Modo.LIVE,
            destinatario=recipient,
            tipo_mensaje=message_type,
            endpoint_url=safe_endpoint,
            payload=payload,
            respuesta_simulada=sim_response,
            external_message_id=sim_id,
            estado=(
                OutboundCapture.Estado.CAPTURADO
                if not is_live
                else OutboundCapture.Estado.ENVIADO
            ),
            conversacion_id_ref=conversacion_id,
            mensaje_id_ref=mensaje_id,
        )
        return OutboundResult(
            success=True,
            captured=not is_live,
            external_message_id=sim_id,
            capture_id=capture.id,
            raw_response=sim_response,
        )

    # Modo producción (live) con envío HTTP real
    try:
        if http_client is not None:
            resp = http_client.post(endpoint, headers=headers, json=payload, timeout=15.0)
        else:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(endpoint, headers=headers, json=payload)
        resp.raise_for_status()
        resp_data = resp.json() if resp.content else {}
        ext_id = adapter.extract_external_message_id(resp_data) or f"live_{uuid.uuid4().hex[:12]}"
        capture = OutboundCapture.objects.create(
            organizacion=channel.organizacion,
            canal=channel,
            modo=OutboundCapture.Modo.LIVE,
            destinatario=recipient,
            tipo_mensaje=message_type,
            endpoint_url=safe_endpoint,
            payload=payload,
            respuesta_simulada=resp_data,
            external_message_id=ext_id,
            estado=OutboundCapture.Estado.ENVIADO,
            conversacion_id_ref=conversacion_id,
            mensaje_id_ref=mensaje_id,
        )
        return OutboundResult(
            success=True,
            captured=False,
            external_message_id=ext_id,
            capture_id=capture.id,
            raw_response=resp_data,
        )
    except httpx.HTTPError as exc:
        err_text = str(exc)
        if channel.tipo == Channel.TipoCanal.TELEGRAM:
            from apps.channels.telegram import redact_telegram_token

            err_text = redact_telegram_token(err_text)
        capture = OutboundCapture.objects.create(
            organizacion=channel.organizacion,
            canal=channel,
            modo=OutboundCapture.Modo.LIVE,
            destinatario=recipient,
            tipo_mensaje=message_type,
            endpoint_url=safe_endpoint,
            payload=payload,
            estado=OutboundCapture.Estado.ERROR,
            error=err_text,
            conversacion_id_ref=conversacion_id,
            mensaje_id_ref=mensaje_id,
        )
        return OutboundResult(
            success=False,
            captured=False,
            capture_id=capture.id,
            error=err_text,
        )
