import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import UTC, datetime

from apps.channels.models import Channel


@dataclass
class NormalizedInboundEvent:
    """Evento normalizado proveniente de cualquier webhook (Meta, Evolution, WebChat)."""

    channel_tipo: str
    channel_external_id: str
    sender_external_id: str
    sender_name: str = ""
    sender_phone: str = ""
    message_type: str = "text"
    content: str = ""
    external_message_id: str = ""
    media_url: str = ""
    media_mime: str = ""
    timestamp: datetime | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class NormalizedStatusEvent:
    """Actualización de estado de entrega (sent, delivered, read, failed)."""

    channel_tipo: str
    channel_external_id: str
    external_message_id: str
    status: str  # enviado | entregado | leido | fallido
    error_detail: str = ""
    raw: dict = field(default_factory=dict)


def verify_meta_hmac_signature(raw_body: bytes, signature_header: str, app_secret: str) -> bool:
    """Verifica la firma `X-Hub-Signature-256: sha256=<hex>` de webhooks Meta."""
    if not app_secret or not signature_header:
        return False
    prefix = "sha256="
    if not signature_header.startswith(prefix):
        return False
    received_sig = signature_header[len(prefix) :].strip().lower()
    if not received_sig:
        return False
    expected_sig = hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected_sig, received_sig)


def compute_meta_hmac_signature(raw_body: bytes, app_secret: str) -> str:
    """Genera el encabezado `sha256=<hex>` válido para un payload (útil en pruebas/simuladores)."""
    digest = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _parse_unix_ts(raw_ts) -> datetime | None:
    if raw_ts in (None, ""):
        return None
    try:
        val = int(raw_ts)
        if val > 10_000_000_000:
            val = val // 1000
        return datetime.fromtimestamp(val, tz=UTC)
    except (TypeError, ValueError):
        return None


_META_STATUS_MAP = {
    "sent": "enviado",
    "delivered": "entregado",
    "read": "leido",
    "failed": "fallido",
}


def extract_meta_channel_identifiers(payload: dict) -> list[tuple[str, str]]:
    """Extrae pares `(tipo_canal, external_id)` presentes en un webhook de Meta."""
    obj_type = payload.get("object", "")
    identifiers: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for entry in payload.get("entry") or []:
        if obj_type == "whatsapp_business_account":
            for change in entry.get("changes") or []:
                value = change.get("value") or {}
                phone_id = str((value.get("metadata") or {}).get("phone_number_id") or "").strip()
                if phone_id:
                    pair = (Channel.TipoCanal.WHATSAPP_CLOUD, phone_id)
                    if pair not in seen:
                        seen.add(pair)
                        identifiers.append(pair)
        elif obj_type == "instagram":
            entry_id = str(entry.get("id") or "").strip()
            if entry_id:
                pair = (Channel.TipoCanal.INSTAGRAM, entry_id)
                if pair not in seen:
                    seen.add(pair)
                    identifiers.append(pair)
        elif obj_type == "page":
            entry_id = str(entry.get("id") or "").strip()
            if entry_id:
                pair = (Channel.TipoCanal.MESSENGER, entry_id)
                if pair not in seen:
                    seen.add(pair)
                    identifiers.append(pair)
    return identifiers


def parse_meta_webhook_payload(
    payload: dict,
) -> tuple[list[NormalizedInboundEvent], list[NormalizedStatusEvent]]:
    """Convierte un payload de Meta (WhatsApp Cloud, Instagram, Messenger) en eventos normalizados."""
    obj_type = payload.get("object", "")
    inbound: list[NormalizedInboundEvent] = []
    statuses: list[NormalizedStatusEvent] = []

    if obj_type == "whatsapp_business_account":
        _parse_whatsapp_cloud(payload, inbound, statuses)
    elif obj_type == "instagram":
        _parse_instagram(payload, inbound, statuses)
    elif obj_type == "page":
        _parse_messenger(payload, inbound, statuses)

    return inbound, statuses


def _parse_whatsapp_cloud(
    payload: dict,
    inbound: list[NormalizedInboundEvent],
    statuses: list[NormalizedStatusEvent],
) -> None:
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            metadata = value.get("metadata") or {}
            phone_number_id = str(metadata.get("phone_number_id") or "").strip()

            contacts_map: dict[str, str] = {}
            for contact in value.get("contacts") or []:
                wa_id = str(contact.get("wa_id") or "").strip()
                name = str((contact.get("profile") or {}).get("name") or "").strip()
                if wa_id:
                    contacts_map[wa_id] = name

            for msg in value.get("messages") or []:
                wa_from = str(msg.get("from") or "").strip()
                if not wa_from:
                    continue
                msg_type = str(msg.get("type") or "text")
                content = ""
                media_url = ""
                media_mime = ""
                extra_meta: dict = {}

                if msg_type == "text":
                    content = str((msg.get("text") or {}).get("body") or "")
                elif msg_type in ("image", "audio", "video", "document", "sticker"):
                    media_obj = msg.get(msg_type) or {}
                    content = str(media_obj.get("caption") or media_obj.get("filename") or f"[{msg_type}]")
                    media_url = str(media_obj.get("url") or "")
                    media_mime = str(media_obj.get("mime_type") or "")
                    if media_obj.get("id"):
                        extra_meta["media_id"] = media_obj["id"]
                    if media_obj.get("filename"):
                        extra_meta["filename"] = media_obj["filename"]
                elif msg_type == "interactive":
                    interactive = msg.get("interactive") or {}
                    i_type = interactive.get("type", "")
                    if i_type == "button_reply":
                        br = interactive.get("button_reply") or {}
                        content = str(br.get("title") or br.get("id") or "")
                        extra_meta["interactive_reply"] = br
                    elif i_type == "list_reply":
                        lr = interactive.get("list_reply") or {}
                        content = str(lr.get("title") or lr.get("id") or "")
                        extra_meta["interactive_reply"] = lr
                elif msg_type == "button":
                    btn = msg.get("button") or {}
                    content = str(btn.get("text") or btn.get("payload") or "")
                    extra_meta["button"] = btn
                    msg_type = "interactive"
                elif msg_type == "location":
                    loc = msg.get("location") or {}
                    content = str(loc.get("name") or f"{loc.get('latitude')}, {loc.get('longitude')}")
                    extra_meta["location"] = loc
                else:
                    msg_type = "text"
                    content = f"[{msg.get('type', 'mensaje')}]"

                # Atribución de anuncios Click-to-WhatsApp (CTWA)
                if msg.get("referral"):
                    extra_meta["ctwa_referral"] = msg["referral"]
                if msg.get("context"):
                    extra_meta["reply_context"] = msg["context"]

                inbound.append(
                    NormalizedInboundEvent(
                        channel_tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
                        channel_external_id=phone_number_id,
                        sender_external_id=wa_from,
                        sender_name=contacts_map.get(wa_from, ""),
                        sender_phone=wa_from,
                        message_type=msg_type,
                        content=content,
                        external_message_id=str(msg.get("id") or ""),
                        media_url=media_url,
                        media_mime=media_mime,
                        timestamp=_parse_unix_ts(msg.get("timestamp")),
                        metadata=extra_meta,
                    )
                )

            for st in value.get("statuses") or []:
                ext_id = str(st.get("id") or "").strip()
                raw_status = str(st.get("status") or "").lower()
                mapped = _META_STATUS_MAP.get(raw_status)
                if not ext_id or not mapped:
                    continue
                err_msg = ""
                if st.get("errors"):
                    first_err = st["errors"][0]
                    err_msg = str(first_err.get("message") or first_err.get("title") or "")
                statuses.append(
                    NormalizedStatusEvent(
                        channel_tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
                        channel_external_id=phone_number_id,
                        external_message_id=ext_id,
                        status=mapped,
                        error_detail=err_msg,
                        raw=st,
                    )
                )


def _parse_instagram(
    payload: dict,
    inbound: list[NormalizedInboundEvent],
    statuses: list[NormalizedStatusEvent],
) -> None:
    for entry in payload.get("entry") or []:
        ig_id = str(entry.get("id") or "").strip()

        # Mensajes directos (DM) y menciones en Stories
        for ev in entry.get("messaging") or []:
            msg = ev.get("message")
            if msg:
                if msg.get("is_echo"):
                    continue
                sender_id = str((ev.get("sender") or {}).get("id") or "").strip()
                if not sender_id:
                    continue
                content = str(msg.get("text") or "")
                msg_type = "text"
                media_url = ""
                extra_meta: dict = {}

                attachments = msg.get("attachments") or []
                if attachments:
                    att = attachments[0]
                    att_type = str(att.get("type") or "image")
                    if att_type in ("image", "audio", "video"):
                        msg_type = att_type
                    elif att_type == "story_mention":
                        extra_meta["story_mention"] = True
                        content = content or "[Mención en historia]"
                    else:
                        msg_type = "document"
                    media_url = str((att.get("payload") or {}).get("url") or "")
                    extra_meta["attachments"] = attachments

                if msg.get("reply_to"):
                    extra_meta["reply_to"] = msg["reply_to"]

                inbound.append(
                    NormalizedInboundEvent(
                        channel_tipo=Channel.TipoCanal.INSTAGRAM,
                        channel_external_id=ig_id,
                        sender_external_id=sender_id,
                        message_type=msg_type,
                        content=content,
                        external_message_id=str(msg.get("mid") or ""),
                        media_url=media_url,
                        timestamp=_parse_unix_ts(ev.get("timestamp")),
                        metadata=extra_meta,
                    )
                )

            elif ev.get("read"):
                mid = str((ev.get("read") or {}).get("mid") or "").strip()
                if mid:
                    statuses.append(
                        NormalizedStatusEvent(
                            channel_tipo=Channel.TipoCanal.INSTAGRAM,
                            channel_external_id=ig_id,
                            external_message_id=mid,
                            status="leido",
                            raw=ev,
                        )
                    )

        # Comentarios en publicaciones / Reels (Comment-to-DM)
        for change in entry.get("changes") or []:
            if change.get("field") != "comments":
                continue
            val = change.get("value") or {}
            from_obj = val.get("from") or {}
            sender_id = str(from_obj.get("id") or "").strip()
            if not sender_id:
                continue
            comment_id = str(val.get("id") or "")
            inbound.append(
                NormalizedInboundEvent(
                    channel_tipo=Channel.TipoCanal.INSTAGRAM,
                    channel_external_id=ig_id,
                    sender_external_id=sender_id,
                    sender_name=str(from_obj.get("username") or ""),
                    message_type="comment",
                    content=str(val.get("text") or ""),
                    external_message_id=comment_id,
                    timestamp=_parse_unix_ts(entry.get("time")),
                    metadata={
                        "comment_id": comment_id,
                        "media_id": (val.get("media") or {}).get("id", ""),
                        "parent_id": val.get("parent_id", ""),
                        "source": "instagram_comment",
                    },
                )
            )


def _parse_messenger(
    payload: dict,
    inbound: list[NormalizedInboundEvent],
    statuses: list[NormalizedStatusEvent],
) -> None:
    for entry in payload.get("entry") or []:
        page_id = str(entry.get("id") or "").strip()

        for ev in entry.get("messaging") or []:
            sender_id = str((ev.get("sender") or {}).get("id") or "").strip()
            msg = ev.get("message")
            postback = ev.get("postback")

            if msg and not msg.get("is_echo") and sender_id:
                content = str(msg.get("text") or "")
                msg_type = "text"
                media_url = ""
                extra_meta: dict = {}

                attachments = msg.get("attachments") or []
                if attachments:
                    att = attachments[0]
                    att_type = str(att.get("type") or "image")
                    msg_type = att_type if att_type in ("image", "audio", "video") else "document"
                    media_url = str((att.get("payload") or {}).get("url") or "")
                    extra_meta["attachments"] = attachments

                inbound.append(
                    NormalizedInboundEvent(
                        channel_tipo=Channel.TipoCanal.MESSENGER,
                        channel_external_id=page_id,
                        sender_external_id=sender_id,
                        message_type=msg_type,
                        content=content,
                        external_message_id=str(msg.get("mid") or ""),
                        media_url=media_url,
                        timestamp=_parse_unix_ts(ev.get("timestamp")),
                        metadata=extra_meta,
                    )
                )
            elif postback and sender_id:
                inbound.append(
                    NormalizedInboundEvent(
                        channel_tipo=Channel.TipoCanal.MESSENGER,
                        channel_external_id=page_id,
                        sender_external_id=sender_id,
                        message_type="interactive",
                        content=str(postback.get("title") or postback.get("payload") or ""),
                        external_message_id=str(postback.get("mid") or ""),
                        timestamp=_parse_unix_ts(ev.get("timestamp")),
                        metadata={"postback": postback},
                    )
                )
            elif ev.get("delivery"):
                for mid in (ev.get("delivery") or {}).get("mids") or []:
                    statuses.append(
                        NormalizedStatusEvent(
                            channel_tipo=Channel.TipoCanal.MESSENGER,
                            channel_external_id=page_id,
                            external_message_id=str(mid),
                            status="entregado",
                            raw=ev,
                        )
                    )

        # Comentarios en publicaciones de página de Facebook
        for change in entry.get("changes") or []:
            if change.get("field") != "feed":
                continue
            val = change.get("value") or {}
            if val.get("item") != "comment" or val.get("verb") != "add":
                continue
            from_obj = val.get("from") or {}
            sender_id = str(from_obj.get("id") or "").strip()
            if not sender_id or sender_id == page_id:
                continue
            comment_id = str(val.get("comment_id") or "")
            inbound.append(
                NormalizedInboundEvent(
                    channel_tipo=Channel.TipoCanal.MESSENGER,
                    channel_external_id=page_id,
                    sender_external_id=sender_id,
                    sender_name=str(from_obj.get("name") or ""),
                    message_type="comment",
                    content=str(val.get("message") or ""),
                    external_message_id=comment_id,
                    timestamp=_parse_unix_ts(val.get("created_time")),
                    metadata={
                        "comment_id": comment_id,
                        "post_id": str(val.get("post_id") or ""),
                        "source": "facebook_comment",
                    },
                )
            )
