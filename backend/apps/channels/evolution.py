import base64
import hashlib
import hmac
import os
from datetime import UTC, datetime
from io import BytesIO

import httpx
import qrcode
from django.conf import settings

from apps.channels.meta import NormalizedInboundEvent, NormalizedStatusEvent
from apps.channels.models import Channel


class EvolutionAPIError(Exception):
    """Error de comunicación con Evolution API v2."""



def evolution_webhook_secret(channel: Channel) -> str:
    """Secreto del webhook de Evolution, derivado de SECRET_KEY y el token del canal.

    Evolution no firma con HMAC; solo puede reenviar cabeceras fijas, así que usamos esta.
    """
    msg = f"evolution:{channel.webhook_public_token}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), msg, hashlib.sha256).hexdigest()

class EvolutionAPIClient:
    """Cliente HTTP para Evolution API v2 (WhatsApp Business QR sin Redis)."""

    def __init__(
        self,
        channel: Channel,
        *,
        http_client: httpx.Client | None = None,
        timeout: float = 15.0,
    ):
        self.channel = channel
        self.uses_shared_server = channel.uses_shared_evolution
        self.base_url = (
            channel.api_base_url
            or os.getenv("EVOLUTION_API_URL", "http://evolution:8080")
        ).rstrip("/")
        self.api_key = channel.access_token or os.getenv("EVOLUTION_API_KEY", "")
        canonical = channel.shared_evolution_instance_name
        if self.uses_shared_server:
            self.instance_name = canonical
        else:
            self.instance_name = channel.external_id or canonical
        self._http_client = http_client
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["apikey"] = self.api_key
        return headers

    def _request(self, method: str, path: str, json_data: dict | None = None) -> dict:
        url = f"{self.base_url}{path}"
        try:
            if self._http_client is not None:
                resp = self._http_client.request(
                    method, url, headers=self._headers(), json=json_data, timeout=self.timeout
                )
            else:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.request(method, url, headers=self._headers(), json=json_data)
            resp.raise_for_status()
            return resp.json() if resp.content else {}
        except httpx.HTTPError as exc:
            raise EvolutionAPIError(f"Error al comunicar con Evolution API ({url}): {exc}") from exc

    def _is_captura_without_mock(self) -> bool:
        return settings.OUTBOUND_MODE != "live" and self._http_client is None

    def create_instance(self, webhook_url: str = "") -> dict:
        if self._is_captura_without_mock():
            return {
                "captured": True,
                "mode": settings.OUTBOUND_MODE,
                "instance": {
                    "instanceName": self.instance_name,
                    "status": "created",
                },
                "webhook_url": webhook_url,
            }
        payload: dict = {
            "instanceName": self.instance_name,
            "qrcode": True,
            "integration": "WHATSAPP-BAILEYS",
        }
        if webhook_url:
            payload["webhook"] = {
                "url": webhook_url,
                "byEvents": False,
                "base64": False,
                "headers": {"x-webhook-secret": evolution_webhook_secret(self.channel)},
                "events": [
                    "MESSAGES_UPSERT",
                    "MESSAGES_UPDATE",
                    "CONNECTION_UPDATE",
                    "QRCODE_UPDATED",
                ],
            }
        try:
            return self._request("POST", "/instance/create", json_data=payload)
        except EvolutionAPIError as exc:
            if "403" not in str(exc):  # 403 = la instancia ya existe: solo actualizamos el webhook
                raise
            org_prefix = f"org_{self.channel.organizacion_id}_"
            if self.uses_shared_server and not self.instance_name.startswith(org_prefix):
                raise EvolutionAPIError(
                    "Nombre de instancia Evolution no autorizado para esta organización."
                ) from exc
            if webhook_url:
                self.set_webhook(webhook_url, evolution_webhook_secret(self.channel))
            return {"instance": {"instanceName": self.instance_name, "status": "exists"}}

    def fetch_qr_code(self) -> dict:
        if self._is_captura_without_mock():
            code_text = f"EVOLUTION-CAPTURA:{self.instance_name}:{self.channel.webhook_public_token}"
            img = qrcode.make(code_text)
            buf = BytesIO()
            img.save(buf, format="PNG")
            qr_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return {
                "captured": True,
                "mode": settings.OUTBOUND_MODE,
                "instance": self.instance_name,
                "pairing_code": "CAPT-1234",
                "qr_data_url": f"data:image/png;base64,{qr_b64}",
                "estado": Channel.EstadoConexion.PENDIENTE_QR,
            }
        data = self._request("GET", f"/instance/connect/{self.instance_name}")
        raw_b64 = data.get("base64") or (data.get("qrcode") or {}).get("base64") or ""
        if raw_b64 and not raw_b64.startswith("data:image/"):
            raw_b64 = f"data:image/png;base64,{raw_b64}"
        return {
            "captured": False,
            "mode": settings.OUTBOUND_MODE,
            "instance": self.instance_name,
            "pairing_code": data.get("pairingCode") or "",
            "qr_data_url": raw_b64,
            "estado": Channel.EstadoConexion.PENDIENTE_QR,
            "raw": data,
        }

    def get_connection_state(self) -> dict:
        if self._is_captura_without_mock():
            return {
                "captured": True,
                "mode": settings.OUTBOUND_MODE,
                "instance": self.instance_name,
                "state": "open" if self.channel.estado == Channel.EstadoConexion.CONECTADO else "close",
                "estado": self.channel.estado,
            }
        data = self._request("GET", f"/instance/connectionState/{self.instance_name}")
        raw_state = str((data.get("instance") or {}).get("state") or data.get("state") or "").lower()
        mapped = _map_evolution_state(raw_state)
        return {
            "captured": False,
            "mode": settings.OUTBOUND_MODE,
            "instance": self.instance_name,
            "state": raw_state,
            "estado": mapped,
            "raw": data,
        }

    def set_webhook(self, webhook_url: str, secret_token: str = "") -> dict:
        # Evolution v2.3 exige el objeto dentro de la clave "webhook" y los nombres byEvents/base64.
        inner: dict = {
            "enabled": True,
            "url": webhook_url,
            "byEvents": False,
            "base64": False,
            "events": [
                "MESSAGES_UPSERT",
                "MESSAGES_UPDATE",
                "CONNECTION_UPDATE",
                "QRCODE_UPDATED",
            ],
        }
        if secret_token:
            inner["headers"] = {"x-webhook-secret": secret_token}
        payload = {"webhook": inner}
        if self._is_captura_without_mock():
            return {"captured": True, "mode": settings.OUTBOUND_MODE, "webhook": payload}
        return self._request("POST", f"/webhook/set/{self.instance_name}", json_data=payload)

    def logout_instance(self) -> dict:
        if self._is_captura_without_mock():
            return {
                "captured": True,
                "mode": settings.OUTBOUND_MODE,
                "instance": self.instance_name,
                "status": "disconnected",
            }
        return self._request("DELETE", f"/instance/logout/{self.instance_name}")


def _map_evolution_state(raw_state: str) -> str:
    state = (raw_state or "").lower()
    if state in ("open", "connected"):
        return Channel.EstadoConexion.CONECTADO
    if state in ("connecting", "qrcode", "pairing"):
        return Channel.EstadoConexion.PENDIENTE_QR
    return Channel.EstadoConexion.DESCONECTADO


_EVO_STATUS_MAP = {
    "SERVER_ACK": "enviado",
    "DELIVERY_ACK": "entregado",
    "READ": "leido",
    "PLAYED": "leido",
    "ERROR": "fallido",
    2: "enviado",
    3: "entregado",
    4: "leido",
}


def parse_evolution_webhook_payload(
    channel: Channel, payload: dict
) -> tuple[list[NormalizedInboundEvent], list[NormalizedStatusEvent], str | None]:
    """Parsea eventos de Evolution API v2 (messages.upsert, messages.update, connection.update)."""
    event_name = str(payload.get("event") or "").lower().replace("_", ".")
    data = payload.get("data") or {}
    inbound: list[NormalizedInboundEvent] = []
    statuses: list[NormalizedStatusEvent] = []
    new_connection_state: str | None = None

    if event_name == "connection.update":
        raw_state = str(data.get("state") or "")
        if raw_state:
            new_connection_state = _map_evolution_state(raw_state)
        return inbound, statuses, new_connection_state

    if event_name == "qrcode.updated":
        return inbound, statuses, Channel.EstadoConexion.PENDIENTE_QR

    if event_name == "messages.update":
        updates = data if isinstance(data, list) else [data]
        for item in updates:
            key = item.get("key") or {}
            ext_id = str(key.get("id") or item.get("keyId") or "").strip()
            raw_st = (item.get("update") or {}).get("status") or item.get("status")
            mapped = _EVO_STATUS_MAP.get(raw_st)
            if ext_id and mapped:
                statuses.append(
                    NormalizedStatusEvent(
                        channel_tipo=Channel.TipoCanal.WHATSAPP_QR,
                        channel_external_id=channel.external_id,
                        external_message_id=ext_id,
                        status=mapped,
                        raw=item,
                    )
                )
        return inbound, statuses, None

    if event_name == "messages.upsert":
        items = data if isinstance(data, list) else [data]
        for item in items:
            key = item.get("key") or {}
            if key.get("fromMe"):
                continue
            remote_jid = str(key.get("remoteJid") or "").strip()
            if not remote_jid or remote_jid.endswith("@g.us"):
                # Ignorar broadcasts/grupos vacíos si no tienen JID válido
                if not remote_jid:
                    continue
            phone = remote_jid.split("@")[0]
            message_obj = item.get("message") or {}

            msg_type = "text"
            content = ""
            media_url = ""
            media_mime = ""

            if "conversation" in message_obj:
                content = str(message_obj.get("conversation") or "")
            elif "extendedTextMessage" in message_obj:
                content = str((message_obj.get("extendedTextMessage") or {}).get("text") or "")
            elif "imageMessage" in message_obj:
                img = message_obj["imageMessage"] or {}
                msg_type = "image"
                content = str(img.get("caption") or "[imagen]")
                media_url = str(img.get("url") or "")
                media_mime = str(img.get("mimetype") or "")
            elif "audioMessage" in message_obj:
                aud = message_obj["audioMessage"] or {}
                msg_type = "audio"
                content = "[audio]"
                media_url = str(aud.get("url") or "")
                media_mime = str(aud.get("mimetype") or "")
            elif "videoMessage" in message_obj:
                vid = message_obj["videoMessage"] or {}
                msg_type = "video"
                content = str(vid.get("caption") or "[video]")
                media_url = str(vid.get("url") or "")
                media_mime = str(vid.get("mimetype") or "")
            elif "documentMessage" in message_obj:
                doc = message_obj["documentMessage"] or {}
                msg_type = "document"
                content = str(doc.get("fileName") or doc.get("caption") or "[documento]")
                media_url = str(doc.get("url") or "")
                media_mime = str(doc.get("mimetype") or "")
            elif "stickerMessage" in message_obj:
                msg_type = "sticker"
                content = "[sticker]"
            else:
                content = "[mensaje]"

            ts = None
            raw_ts = item.get("messageTimestamp")
            if raw_ts is not None:
                try:
                    ts = datetime.fromtimestamp(int(raw_ts), tz=UTC)
                except (TypeError, ValueError):
                    ts = None

            inbound.append(
                NormalizedInboundEvent(
                    channel_tipo=Channel.TipoCanal.WHATSAPP_QR,
                    channel_external_id=channel.external_id,
                    sender_external_id=phone,
                    sender_name=str(item.get("pushName") or ""),
                    sender_phone=phone,
                    message_type=msg_type,
                    content=content,
                    external_message_id=str(key.get("id") or ""),
                    media_url=media_url,
                    media_mime=media_mime,
                    timestamp=ts,
                    metadata={"remote_jid": remote_jid, "instance": payload.get("instance", "")},
                )
            )

    return inbound, statuses, None
