import hmac
import re
from datetime import UTC, datetime

import httpx
from django.conf import settings

from apps.channels.meta import NormalizedInboundEvent
from apps.channels.models import Channel

DEFAULT_TELEGRAM_API_URL = "https://api.telegram.org"
_BOT_TOKEN_PATH_RE = re.compile(r"(/bot)([^/]+)(/)")


class TelegramAPIError(Exception):
    """Error de comunicación con la API de Telegram Bot."""


def redact_telegram_token(url: str) -> str:
    """Enmascara el Bot Token en URLs antes de guardar en capturas o logs."""
    return _BOT_TOKEN_PATH_RE.sub(r"\1***REDACTED***\3", url or "")


def verify_telegram_secret_token(received_token: str, expected_secret: str) -> bool:
    """Verifica la cabecera `X-Telegram-Bot-Api-Secret-Token` con comparación constante."""
    if not expected_secret or not received_token:
        return False
    return hmac.compare_digest(expected_secret.strip(), received_token.strip())


def _parse_tg_timestamp(raw_ts) -> datetime | None:
    if raw_ts in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(int(raw_ts), tz=UTC)
    except (TypeError, ValueError):
        return None


def _extract_sender_name(msg: dict) -> str:
    sender = msg.get("from") or msg.get("chat") or {}
    first = str(sender.get("first_name") or "").strip()
    last = str(sender.get("last_name") or "").strip()
    full = f"{first} {last}".strip()
    if full:
        return full
    username = str(sender.get("username") or "").strip()
    if username:
        return f"@{username}"
    title = str((msg.get("chat") or {}).get("title") or "").strip()
    return title


def parse_telegram_update(channel: Channel, payload: dict) -> list[NormalizedInboundEvent]:
    """Convierte un Update de Telegram Bot API en eventos entrantes normalizados."""
    if not isinstance(payload, dict):
        return []

    msg = payload.get("message") or payload.get("edited_message") or payload.get("channel_post")
    if not isinstance(msg, dict):
        return []

    sender = msg.get("from") or {}
    # Ignorar mensajes enviados por el propio bot para evitar bucles
    if sender.get("is_bot") and channel.external_id and str(sender.get("id") or "") == str(channel.external_id):
        return []

    chat = msg.get("chat") or {}
    chat_id = str(chat.get("id") or "").strip()
    if not chat_id:
        return []

    message_id = msg.get("message_id")
    ext_msg_id = f"tg_{chat_id}_{message_id}" if message_id is not None else ""
    sender_name = _extract_sender_name(msg)
    ts = _parse_tg_timestamp(msg.get("date"))

    msg_type = "text"
    content = ""
    media_mime = ""
    extra_meta: dict = {
        "telegram_update_id": payload.get("update_id"),
        "telegram_chat_id": chat_id,
        "telegram_chat_type": chat.get("type", ""),
        "telegram_message_id": message_id,
        "telegram_username": sender.get("username", ""),
    }

    if isinstance(msg.get("text"), str) and msg["text"]:
        msg_type = "text"
        content = msg["text"]
    elif isinstance(msg.get("photo"), list) and msg["photo"]:
        msg_type = "image"
        best = msg["photo"][-1]
        content = str(msg.get("caption") or "[Foto de Telegram]")
        extra_meta["telegram_file_id"] = best.get("file_id", "")
    elif isinstance(msg.get("document"), dict):
        msg_type = "document"
        doc = msg["document"]
        content = str(msg.get("caption") or doc.get("file_name") or "[Documento de Telegram]")
        media_mime = str(doc.get("mime_type") or "")
        extra_meta["telegram_file_id"] = doc.get("file_id", "")
        extra_meta["filename"] = doc.get("file_name", "")
    elif isinstance(msg.get("voice"), dict) or isinstance(msg.get("audio"), dict):
        msg_type = "audio"
        audio = msg.get("voice") or msg.get("audio") or {}
        content = str(msg.get("caption") or "[Audio de Telegram]")
        media_mime = str(audio.get("mime_type") or "audio/ogg")
        extra_meta["telegram_file_id"] = audio.get("file_id", "")
    elif isinstance(msg.get("video"), dict):
        msg_type = "video"
        vid = msg["video"]
        content = str(msg.get("caption") or "[Video de Telegram]")
        media_mime = str(vid.get("mime_type") or "video/mp4")
        extra_meta["telegram_file_id"] = vid.get("file_id", "")
    elif isinstance(msg.get("sticker"), dict):
        msg_type = "sticker"
        stk = msg["sticker"]
        content = str(stk.get("emoji") or "[Sticker]")
        extra_meta["telegram_file_id"] = stk.get("file_id", "")
    elif isinstance(msg.get("location"), dict):
        msg_type = "location"
        loc = msg["location"]
        content = f"Ubicación: {loc.get('latitude')}, {loc.get('longitude')}"
        extra_meta["location"] = loc
    else:
        content = str(msg.get("caption") or "[Mensaje de Telegram]")

    return [
        NormalizedInboundEvent(
            channel_tipo=Channel.TipoCanal.TELEGRAM,
            channel_external_id=channel.external_id or channel.webhook_public_token,
            sender_external_id=chat_id,
            sender_name=sender_name or f"Telegram {chat_id}",
            message_type=msg_type,
            content=content,
            external_message_id=ext_msg_id,
            media_mime=media_mime,
            timestamp=ts,
            metadata=extra_meta,
        )
    ]


class TelegramAPIClient:
    """Cliente minimalista para Telegram Bot API (respetando OUTBOUND_MODE=captura)."""

    def __init__(self, channel: Channel, *, http_client: httpx.Client | None = None):
        self.channel = channel
        self.base_url = (channel.api_base_url or DEFAULT_TELEGRAM_API_URL).rstrip("/")
        self.bot_token = channel.access_token
        self.http_client = http_client

    def _endpoint(self, method: str) -> str:
        return f"{self.base_url}/bot{self.bot_token}/{method}"

    def _request(self, method: str, payload: dict | None = None) -> dict:
        if not self.bot_token:
            raise TelegramAPIError("El canal de Telegram no tiene Bot Token configurado.")
        url = self._endpoint(method)
        try:
            if self.http_client is not None:
                resp = (
                    self.http_client.post(url, json=payload, timeout=15.0)
                    if payload is not None
                    else self.http_client.get(url, timeout=15.0)
                )
            else:
                with httpx.Client(timeout=15.0) as client:
                    resp = (
                        client.post(url, json=payload)
                        if payload is not None
                        else client.get(url)
                    )
            resp.raise_for_status()
            data = resp.json() if resp.content else {}
            if not data.get("ok", True):
                raise TelegramAPIError(data.get("description") or "Error de Telegram Bot API.")
            return data
        except httpx.HTTPError as exc:
            raise TelegramAPIError(
                f"Error al comunicar con Telegram Bot API ({method}): {redact_telegram_token(str(exc))}"
            ) from None

    def get_me(self) -> dict:
        if settings.OUTBOUND_MODE != "live":
            return {
                "ok": True,
                "captured": True,
                "mode": settings.OUTBOUND_MODE,
                "result": {
                    "id": self.channel.external_id or f"bot_{self.channel.id}",
                    "is_bot": True,
                    "username": (self.channel.nombre_cuenta or "").lstrip("@") or f"crm_bot_{self.channel.id}",
                },
            }
        return self._request("getMe")

    def set_webhook(self, *, webhook_url: str, secret_token: str) -> dict:
        if not secret_token:
            raise TelegramAPIError(
                "Debes configurar un Secret Token (App Secret) antes de registrar el webhook de Telegram."
            )
        if settings.OUTBOUND_MODE != "live":
            return {
                "ok": True,
                "captured": True,
                "mode": settings.OUTBOUND_MODE,
                "webhook_url": webhook_url,
                "description": "Webhook de Telegram simulado en modo captura (sin llamada externa).",
            }
        return self._request(
            "setWebhook",
            {
                "url": webhook_url,
                "secret_token": secret_token,
                "allowed_updates": ["message", "edited_message", "channel_post"],
            },
        )

    def delete_webhook(self) -> dict:
        if settings.OUTBOUND_MODE != "live":
            return {"ok": True, "captured": True, "mode": settings.OUTBOUND_MODE}
        return self._request("deleteWebhook", {"drop_pending_updates": False})
