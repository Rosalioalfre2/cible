import base64
import email
import email.policy
import hashlib
import hmac
import html
import imaplib
import json
import logging
import re
import secrets
import smtplib
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, getaddresses, make_msgid, parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode

import httpx
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone

from apps.channels.models import Channel, EmailAccount, EmailTemplate, OutboundCapture
from apps.channels.observability import log_structured
from apps.channels.validators import (
    MAX_EMAIL_MESSAGE_BYTES,
    validate_email_attachment_bytes,
)
from apps.contacts.models import Contact, HabeasDataRecord

logger = logging.getLogger("apps.channels.email")

GMAIL_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GMAIL_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1"
GMAIL_DEFAULT_SCOPES = "https://www.googleapis.com/auth/gmail.modify"

GRAPH_AUTH_URL_TPL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize"
GRAPH_TOKEN_URL_TPL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
GRAPH_API_BASE = "https://graph.microsoft.com/v1.0"
GRAPH_DEFAULT_SCOPES = "offline_access https://graph.microsoft.com/Mail.Read https://graph.microsoft.com/Mail.Send"

_SUBJECT_PREFIX_RE = re.compile(r"^\s*((re|fwd|fw|rv|res|aw)\s*:\s*)+", re.IGNORECASE)
_TEMPLATE_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")
_WHITESPACE_RE = re.compile(r"\s+")

_BOUNCE_SENDER_TOKENS = (
    "mailer-daemon",
    "postmaster@",
    "mail-delivery-subsystem",
    "bounces@",
    "bounce@",
    "autoreply@",
    "auto-reply@",
)
_IGNORED_PRECEDENCE = {"bulk", "junk", "list", "auto_reply", "auto-reply"}

_SAFE_HTML_TAGS = {
    "p",
    "br",
    "div",
    "span",
    "b",
    "strong",
    "i",
    "em",
    "u",
    "s",
    "ul",
    "ol",
    "li",
    "a",
    "blockquote",
    "pre",
    "code",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "table",
    "thead",
    "tbody",
    "tr",
    "td",
    "th",
    "hr",
    "img",
}
_VOID_HTML_TAGS = {"br", "hr", "img"}
_DROP_CONTENT_TAGS = {"script", "style", "iframe", "object", "embed", "noscript", "svg", "math", "form"}


# ---------------------------------------------------------------------------
# HTML Sanitizer & Text Helpers
# ---------------------------------------------------------------------------


class _SafeEmailHTMLParser(HTMLParser):
    def __init__(self, *, allow_remote_images: bool = False):
        super().__init__(convert_charrefs=False)
        self.allow_remote_images = allow_remote_images
        self.parts: list[str] = []
        self._skip_depth = 0
        self.blocked_remote_images = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in _DROP_CONTENT_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0 or t not in _SAFE_HTML_TAGS:
            return

        safe_attrs: list[str] = []
        if t == "a":
            href = ""
            for k, v in attrs:
                if k.lower() == "href" and v:
                    clean = v.strip()
                    low = clean.lower()
                    if low.startswith(("http://", "https://", "mailto:")):
                        href = clean
            if href:
                safe_attrs.append(f'href="{html.escape(href, quote=True)}"')
                safe_attrs.append('target="_blank"')
                safe_attrs.append('rel="noopener noreferrer"')
        elif t == "img":
            alt = ""
            src = ""
            for k, v in attrs:
                kl = k.lower()
                if kl == "alt" and v:
                    alt = v.strip()
                elif kl == "src" and v:
                    src = v.strip()
            low_src = src.lower()
            is_remote = low_src.startswith(("http://", "https://", "//"))
            if is_remote and not self.allow_remote_images:
                self.blocked_remote_images += 1
                safe_attrs.append('data-blocked-image="true"')
                safe_attrs.append(f'alt="{html.escape(alt or "Imagen remota bloqueada", quote=True)}"')
            elif low_src.startswith(("http://", "https://", "data:image/png;base64,", "data:image/jpeg;base64,", "data:image/webp;base64,")):
                safe_attrs.append(f'src="{html.escape(src, quote=True)}"')
                if alt:
                    safe_attrs.append(f'alt="{html.escape(alt, quote=True)}"')
            else:
                # Bloquear esquemas peligrosos (javascript:, data:image/svg+xml, etc.)
                self.blocked_remote_images += 1
                safe_attrs.append('data-blocked-image="true"')
                safe_attrs.append(f'alt="{html.escape(alt or "Imagen bloqueada", quote=True)}"')
        elif t in ("td", "th"):
            for k, v in attrs:
                if k.lower() in ("colspan", "rowspan") and v and v.isdigit():
                    safe_attrs.append(f'{k.lower()}="{v}"')

        attr_str = (" " + " ".join(safe_attrs)) if safe_attrs else ""
        if t in _VOID_HTML_TAGS:
            self.parts.append(f"<{t}{attr_str} />")
        else:
            self.parts.append(f"<{t}{attr_str}>")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _DROP_CONTENT_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0 or t not in _SAFE_HTML_TAGS or t in _VOID_HTML_TAGS:
            return
        self.parts.append(f"</{t}>")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        self.parts.append(html.escape(data))

    def handle_entityref(self, name: str) -> None:
        if self._skip_depth > 0:
            return
        self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._skip_depth > 0:
            return
        self.parts.append(f"&#{name};")


def sanitize_email_html(raw_html: str, *, allow_remote_images: bool = False) -> tuple[str, int]:
    """Sanea HTML de correo eliminando scripts/eventos y bloqueando imágenes remotas por defecto."""
    if not raw_html:
        return "", 0
    parser = _SafeEmailHTMLParser(allow_remote_images=allow_remote_images)
    parser.feed(raw_html)
    parser.close()
    return "".join(parser.parts), parser.blocked_remote_images


def html_to_plain_text(raw_html: str) -> str:
    """Convierte HTML a texto plano legible eliminando scripts/estilos."""
    if not raw_html:
        return ""
    sanitized, _ = sanitize_email_html(raw_html, allow_remote_images=False)
    text = re.sub(r"<\s*(br|p|div|li|tr|h[1-6])\b[^>]*>", "\n", sanitized, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def normalize_email_subject(subject: str) -> str:
    """Normaliza un asunto de correo removiendo prefijos Re:/Fwd:/RV: repetidos."""
    cleaned = _SUBJECT_PREFIX_RE.sub("", (subject or "").strip())
    return _WHITESPACE_RE.sub(" ", cleaned).strip().lower()


def ensure_reply_subject(subject: str) -> str:
    clean = (subject or "").strip()
    if not clean:
        return "Re: Consulta"
    if re.match(r"^\s*re\s*:", clean, flags=re.IGNORECASE):
        return clean
    return f"Re: {clean}"


def extract_template_variables(text: str) -> list[str]:
    seen: list[str] = []
    for match in _TEMPLATE_VAR_RE.findall(text or ""):
        if match not in seen:
            seen.append(match)
    return seen


def render_email_template(
    template: EmailTemplate,
    context: dict[str, str],
) -> dict[str, str]:
    """Renderiza asunto, cuerpo texto y cuerpo HTML sustituyendo variables `{{var}}` y firma."""

    def _subst(raw: str) -> str:
        def _repl(m: re.Match) -> str:
            key = m.group(1)
            return str(context.get(key, m.group(0)))

        return _TEMPLATE_VAR_RE.sub(_repl, raw or "")

    asunto = _subst(template.asunto)
    cuerpo_texto = _subst(template.cuerpo_texto)
    cuerpo_html = _subst(template.cuerpo_html)
    firma = _subst(template.firma_area).strip()
    if firma:
        if cuerpo_texto:
            cuerpo_texto = f"{cuerpo_texto.rstrip()}\n\n--\n{firma}"
        else:
            cuerpo_texto = firma
        if cuerpo_html:
            cuerpo_html = f"{cuerpo_html}<br/><hr/><p>{html.escape(firma).replace(chr(10), '<br/>')}</p>"
    return {
        "asunto": asunto,
        "cuerpo_texto": cuerpo_texto,
        "cuerpo_html": cuerpo_html,
        "firma_area": firma,
    }


# ---------------------------------------------------------------------------
# Unsubscribe Token (List-Unsubscribe One-Click) & Habeas Data Opt-Out
# ---------------------------------------------------------------------------


def make_unsubscribe_token(organizacion_id: int, correo: str, canal_id: int | None = None) -> str:
    """Genera un token firmado HMAC-SHA256 para baja de un clic (List-Unsubscribe)."""
    payload = {
        "o": int(organizacion_id),
        "e": (correo or "").strip().lower(),
        "c": int(canal_id) if canal_id else 0,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(
        f"crm-unsub:{settings.SECRET_KEY}".encode(),
        b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()[:32]
    return f"{b64}.{sig}"


def verify_unsubscribe_token(token: str) -> dict | None:
    """Valida un token de baja firmado y retorna `{organizacion_id, correo, canal_id}` o None."""
    if not token or "." not in token:
        return None
    parts = token.split(".", 1)
    if len(parts) != 2:
        return None
    b64, sig = parts
    expected = hmac.new(
        f"crm-unsub:{settings.SECRET_KEY}".encode(),
        b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()[:32]
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        padded = b64 + "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        correo = str(data.get("e") or "").strip().lower()
        org_id = int(data.get("o") or 0)
        canal_id = int(data.get("c") or 0) or None
        if not correo or org_id <= 0:
            return None
        return {"organizacion_id": org_id, "correo": correo, "canal_id": canal_id}
    except Exception:
        return None


def is_email_opted_out(organizacion_id: int, correo: str) -> bool:
    """Indica si el correo tiene revocación Habeas Data (Opt-Out) en la organización."""
    clean = (correo or "").strip().lower()
    if not clean:
        return False
    return Contact.objects.filter(
        organizacion_id=organizacion_id,
        correo__iexact=clean,
        habeas_data_estado=Contact.HabeasDataEstado.OPT_OUT,
    ).exists()


@transaction.atomic
def process_email_unsubscribe(
    token: str,
    *,
    ip: str | None = None,
    evidencia: str = "List-Unsubscribe One-Click",
) -> dict | None:
    """Procesa una baja de un clic: marca contacto como OPT_OUT y pausa bots en hilos abiertos."""
    parsed = verify_unsubscribe_token(token)
    if not parsed:
        return None

    org_id = parsed["organizacion_id"]
    correo = parsed["correo"]
    now = timezone.now()

    contact = Contact.objects.filter(organizacion_id=org_id, correo__iexact=correo).first()
    if contact is None:
        local_name = correo.split("@")[0].replace(".", " ").replace("_", " ").strip().title()
        contact = Contact.objects.create(
            organizacion_id=org_id,
            nombre=local_name or correo,
            correo=correo,
            canal_origen="email",
            habeas_data_estado=Contact.HabeasDataEstado.OPT_OUT,
            habeas_data_fecha=now,
            habeas_data_canal="email",
            habeas_data_nota="Baja de un clic (List-Unsubscribe)",
        )
    else:
        contact.habeas_data_estado = Contact.HabeasDataEstado.OPT_OUT
        contact.habeas_data_fecha = now
        contact.habeas_data_canal = "email"
        contact.habeas_data_nota = "Baja de un clic (List-Unsubscribe)"
        contact.save(
            update_fields=[
                "habeas_data_estado",
                "habeas_data_fecha",
                "habeas_data_canal",
                "habeas_data_nota",
                "actualizado_en",
            ]
        )

    HabeasDataRecord.objects.create(
        organizacion_id=org_id,
        contacto=contact,
        estado=Contact.HabeasDataEstado.OPT_OUT,
        canal="email",
        fuente="list_unsubscribe",
        evidencia=evidencia[:500],
        ip=ip,
    )

    # Pausar bot en conversaciones abiertas de correo para este remitente
    from apps.inbox.models import Conversation

    Conversation.objects.filter(
        organizacion_id=org_id,
        canal__tipo=Channel.TipoCanal.EMAIL,
        contacto_external_id__iexact=correo,
        estado__in=[Conversation.Estado.ABIERTA, Conversation.Estado.PENDIENTE],
    ).update(
        bot_pausado=True,
        bot_pausado_motivo="Contacto solicitó baja por List-Unsubscribe (Opt-Out)",
    )

    log_structured(
        logger,
        logging.INFO,
        "email.unsubscribed",
        organizacion_id=org_id,
        contacto_id=contact.id,
        canal_id=parsed["canal_id"],
    )
    return {
        "ok": True,
        "contacto_id": contact.id,
        "correo": correo,
        "habeas_data_estado": contact.habeas_data_estado,
    }


# ---------------------------------------------------------------------------
# Inbound MIME Parsing, Filtering & Threading
# ---------------------------------------------------------------------------


@dataclass
class ParsedEmailAttachment:
    filename: str
    content_type: str
    data: bytes


@dataclass
class ParsedEmail:
    message_id: str
    in_reply_to: str
    references: list[str]
    subject: str
    normalized_subject: str
    from_name: str
    from_email: str
    to: list[str]
    cc: list[str]
    bcc: list[str]
    date: datetime
    body_text: str
    body_html_sanitized: str
    blocked_remote_images: int = 0
    attachments: list[ParsedEmailAttachment] = field(default_factory=list)


@dataclass
class EmailIngestResult:
    status: str  # ingested | duplicate | ignored | error
    reason: str = ""
    message_id: int | None = None
    conversation_id: int | None = None


def _extract_email_list(msg, header_name: str) -> list[str]:
    values = msg.get_all(header_name, [])
    if not values:
        return []
    result: list[str] = []
    for _name, addr in getaddresses([str(v) for v in values]):
        clean = (addr or "").strip().lower()
        if clean and clean not in result:
            result.append(clean)
    return result


def _extract_message_ids(raw_header: str) -> list[str]:
    if not raw_header:
        return []
    ids = re.findall(r"<[^>]+>", str(raw_header))
    if ids:
        return [i.strip() for i in ids]
    tokens = [tok.strip() for tok in str(raw_header).split() if tok.strip()]
    return tokens


def should_ignore_inbound_email(msg) -> tuple[bool, str]:
    """Detecta bounces, auto-respuestas (Auto-Submitted/Precedence) y spam obvio."""
    auto_submitted = str(msg.get("Auto-Submitted", "") or "").strip().lower()
    if auto_submitted and auto_submitted != "no":
        return True, f"auto_submitted:{auto_submitted}"

    precedence = str(msg.get("Precedence", "") or "").strip().lower()
    if precedence in _IGNORED_PRECEDENCE:
        return True, f"precedence:{precedence}"

    if msg.get("X-Autoreply") or msg.get("X-Autorespond"):
        return True, "x_autoreply"

    suppress = str(msg.get("X-Auto-Response-Suppress", "") or "").strip().lower()
    if "oof" in suppress or "autoreply" in suppress:
        return True, f"auto_response_suppress:{suppress}"

    spam_flag = str(msg.get("X-Spam-Flag", "") or "").strip().lower()
    spam_status = str(msg.get("X-Spam-Status", "") or "").strip().lower()
    if spam_flag == "yes" or spam_status.startswith("yes"):
        return True, "spam_header"

    content_type = (msg.get_content_type() or "").lower()
    if content_type in ("multipart/report", "message/delivery-status"):
        return True, f"bounce_content_type:{content_type}"

    return_path = str(msg.get("Return-Path", "") or "").strip()
    if return_path == "<>":
        return True, "bounce_empty_return_path"

    _from_name, from_addr = parseaddr(str(msg.get("From", "") or ""))
    from_lower = (from_addr or "").strip().lower()
    if any(tok in from_lower for tok in _BOUNCE_SENDER_TOKENS):
        return True, f"bounce_sender:{from_lower}"

    if msg.is_multipart():
        for part in msg.walk():
            if (part.get_content_type() or "").lower() == "message/delivery-status":
                return True, "bounce_delivery_status_part"

    return False, ""


def parse_raw_email(raw_bytes: bytes) -> tuple[ParsedEmail | None, str]:
    """Parsea un mensaje RFC 5322 con stdlib `email`, saneando HTML y validando límites."""
    if not raw_bytes:
        return None, "empty_message"
    if len(raw_bytes) > MAX_EMAIL_MESSAGE_BYTES:
        return None, f"message_too_large:{len(raw_bytes)}"

    msg = email.message_from_bytes(raw_bytes, policy=email.policy.default)
    ignored, reason = should_ignore_inbound_email(msg)
    if ignored:
        return None, f"ignored:{reason}"

    from_name, from_addr = parseaddr(str(msg.get("From", "") or ""))
    from_email = (from_addr or "").strip().lower()
    if not from_email:
        return None, "missing_from"

    raw_msg_id = str(msg.get("Message-ID", "") or "").strip()
    if raw_msg_id:
        ids = _extract_message_ids(raw_msg_id)
        message_id = ids[0] if ids else raw_msg_id[:160]
    else:
        digest = hashlib.sha256(raw_bytes[:4096]).hexdigest()[:24]
        message_id = f"<generated-{digest}@crm.local>"

    in_reply_to_list = _extract_message_ids(str(msg.get("In-Reply-To", "") or ""))
    in_reply_to = in_reply_to_list[0] if in_reply_to_list else ""
    references = _extract_message_ids(str(msg.get("References", "") or ""))

    subject = str(msg.get("Subject", "") or "").strip()
    norm_subject = normalize_email_subject(subject)

    raw_date = msg.get("Date")
    parsed_dt = timezone.now()
    if raw_date:
        try:
            dt = parsedate_to_datetime(str(raw_date))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            parsed_dt = dt.astimezone(UTC)
        except Exception:
            parsed_dt = timezone.now()

    text_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[ParsedEmailAttachment] = []

    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            disp = (part.get_content_disposition() or "").lower()
            ctype = (part.get_content_type() or "application/octet-stream").lower()
            filename = part.get_filename()
            if disp == "attachment" or filename:
                payload_bytes = part.get_payload(decode=True) or b""
                attachments.append(
                    ParsedEmailAttachment(
                        filename=filename or "adjunto",
                        content_type=ctype,
                        data=payload_bytes,
                    )
                )
            elif ctype == "text/plain" and disp != "attachment":
                try:
                    text_parts.append(part.get_content())
                except Exception:
                    raw_p = part.get_payload(decode=True) or b""
                    text_parts.append(raw_p.decode("utf-8", errors="replace"))
            elif ctype == "text/html" and disp != "attachment":
                try:
                    html_parts.append(part.get_content())
                except Exception:
                    raw_p = part.get_payload(decode=True) or b""
                    html_parts.append(raw_p.decode("utf-8", errors="replace"))
    else:
        ctype = (msg.get_content_type() or "text/plain").lower()
        try:
            content_val = msg.get_content()
        except Exception:
            raw_p = msg.get_payload(decode=True) or b""
            content_val = raw_p.decode("utf-8", errors="replace")
        if ctype == "text/html":
            html_parts.append(str(content_val))
        else:
            text_parts.append(str(content_val))

    raw_html = "\n".join(html_parts).strip()
    sanitized_html, blocked_imgs = sanitize_email_html(raw_html, allow_remote_images=False)
    body_text = "\n".join(p.strip() for p in text_parts if p and p.strip()).strip()
    if not body_text and sanitized_html:
        body_text = html_to_plain_text(sanitized_html)

    return (
        ParsedEmail(
            message_id=message_id[:160],
            in_reply_to=in_reply_to[:160],
            references=references,
            subject=subject[:200],
            normalized_subject=norm_subject,
            from_name=(from_name or "").strip()[:160],
            from_email=from_email[:160],
            to=_extract_email_list(msg, "To"),
            cc=_extract_email_list(msg, "Cc"),
            bcc=_extract_email_list(msg, "Bcc"),
            date=parsed_dt,
            body_text=body_text,
            body_html_sanitized=sanitized_html,
            blocked_remote_images=blocked_imgs,
            attachments=attachments,
        ),
        "",
    )


def _save_email_attachments(
    attachments: list[ParsedEmailAttachment],
    *,
    organizacion_id: int | None = None,
) -> tuple[list[dict], list[dict], tuple[str, bytes, str] | None]:
    """Valida y persiste adjuntos de correo en MEDIA_ROOT con prefijo por organización."""
    saved: list[dict] = []
    rejected: list[dict] = []
    first_file: tuple[str, bytes, str] | None = None
    now = timezone.now()
    org_prefix = f"org_{organizacion_id}/" if organizacion_id else ""

    for att in attachments:
        ok, err = validate_email_attachment_bytes(att.filename, att.content_type, att.data)
        if not ok:
            rejected.append(
                {
                    "filename": att.filename,
                    "mime": att.content_type,
                    "size": len(att.data),
                    "reason": err,
                }
            )
            continue

        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(att.filename).name)[:100] or "adjunto"
        rel_path = f"{org_prefix}inbox/attachments/email/{now:%Y/%m}/{uuid.uuid4().hex[:12]}_{safe_name}"
        stored_path = default_storage.save(rel_path, ContentFile(att.data))
        url = default_storage.url(stored_path)
        saved.append(
            {
                "filename": Path(att.filename).name,
                "mime": att.content_type,
                "size": len(att.data),
                "path": stored_path,
                "url": url,
            }
        )
        if first_file is None:
            first_file = (safe_name, att.data, att.content_type)

    return saved, rejected, first_file


def _resolve_email_conversation(channel: Channel, parsed: ParsedEmail):
    """Encuentra el hilo por In-Reply-To/References o por asunto normalizado + remitente."""
    from apps.inbox.models import Conversation, Message

    # 1) Hilo por In-Reply-To / References
    ref_ids: list[str] = []
    if parsed.in_reply_to:
        ref_ids.append(parsed.in_reply_to)
    for ref in reversed(parsed.references):
        if ref and ref not in ref_ids:
            ref_ids.append(ref)

    if ref_ids:
        ref_msg = (
            Message.objects.filter(
                organizacion=channel.organizacion,
                conversacion__canal=channel,
                external_message_id__in=ref_ids,
            )
            .select_related("conversacion")
            .order_by("-id")
            .first()
        )
        if ref_msg:
            conv = ref_msg.conversacion
            if conv.estado in (Conversation.Estado.RESUELTA, Conversation.Estado.CERRADA):
                conv.estado = Conversation.Estado.ABIERTA
                conv.save(update_fields=["estado", "actualizado_en"])
            return conv, False

    # 2) Fallback: asunto normalizado + remitente en conversaciones activas
    if parsed.normalized_subject:
        candidates = Conversation.objects.filter(
            organizacion=channel.organizacion,
            canal=channel,
            contacto_external_id__iexact=parsed.from_email,
            estado__in=[Conversation.Estado.ABIERTA, Conversation.Estado.PENDIENTE],
        ).order_by("-ultimo_mensaje_en", "-id")[:25]
        for cand in candidates:
            cand_norm = (cand.metadata or {}).get("normalized_subject") or normalize_email_subject(
                cand.asunto
            )
            if cand_norm and cand_norm == parsed.normalized_subject:
                return cand, False

    # 3) Nueva conversación
    contact = Contact.objects.filter(
        organizacion=channel.organizacion, correo__iexact=parsed.from_email
    ).first()

    conv = Conversation.objects.create(
        organizacion=channel.organizacion,
        canal=channel,
        departamento=channel.departamento_default,
        contacto_external_id=parsed.from_email,
        contacto_nombre=parsed.from_name or (contact.nombre_completo if contact else parsed.from_email),
        contacto_id_ref=contact.id if contact else None,
        asunto=parsed.subject or "(Sin asunto)",
        estado=Conversation.Estado.ABIERTA,
        metadata={
            "normalized_subject": parsed.normalized_subject,
            "email_from": parsed.from_email,
            "email_cc": parsed.cc,
            "last_message_id": parsed.message_id,
        },
    )
    return conv, True


@transaction.atomic
def ingest_raw_email(
    account: EmailAccount,
    raw_bytes: bytes,
    *,
    uid: int | None = None,
) -> EmailIngestResult:
    """Ingesta un correo crudo RFC 5322 a Inbox (Conversation + Message + NOTIFY SSE)."""
    from apps.inbox.models import Message
    from apps.inbox.realtime import publish_inbox_event
    from apps.inbox.services import (
        apply_sla_to_conversation,
        assign_conversation_acd,
        is_bot_paused,
        send_conversation_message,
    )

    channel = account.canal
    parsed, err_reason = parse_raw_email(raw_bytes)
    if parsed is None:
        if err_reason.startswith("ignored:"):
            log_structured(
                logger,
                logging.INFO,
                "email.inbound_ignored",
                organizacion_id=channel.organizacion_id,
                canal_id=channel.id,
                reason=err_reason,
            )
            return EmailIngestResult(status="ignored", reason=err_reason)
        return EmailIngestResult(status="error", reason=err_reason)

    # Ignorar correos enviados por nuestra propia cuenta para evitar eco
    if parsed.from_email == account.direccion_correo.strip().lower():
        return EmailIngestResult(status="ignored", reason="self_sender")

    # Deduplicación por Message-ID
    existing = Message.objects.filter(
        organizacion=channel.organizacion,
        external_message_id=parsed.message_id,
    ).first()
    if existing:
        log_structured(
            logger,
            logging.INFO,
            "email.inbound_duplicate",
            organizacion_id=channel.organizacion_id,
            canal_id=channel.id,
            message_id=parsed.message_id,
            existing_id=existing.id,
        )
        return EmailIngestResult(
            status="duplicate",
            reason="duplicate_message_id",
            message_id=existing.id,
            conversation_id=existing.conversacion_id,
        )

    conversation, is_new = _resolve_email_conversation(channel, parsed)
    saved_attachments, rejected_attachments, first_file = _save_email_attachments(
        parsed.attachments, organizacion_id=channel.organizacion_id
    )

    msg_tipo = Message.TipoMensaje.TEXT
    media_url = ""
    media_mime = ""
    if saved_attachments:
        first_att = saved_attachments[0]
        media_url = first_att["url"]
        media_mime = first_att["mime"]
        msg_tipo = (
            Message.TipoMensaje.IMAGE
            if media_mime.startswith("image/")
            else Message.TipoMensaje.DOCUMENT
        )

    msg_metadata = {
        "message_id": parsed.message_id,
        "in_reply_to": parsed.in_reply_to,
        "references": parsed.references,
        "subject": parsed.subject,
        "from_email": parsed.from_email,
        "from_name": parsed.from_name,
        "to": parsed.to,
        "cc": parsed.cc,
        "bcc": parsed.bcc,
        "html_sanitizado": parsed.body_html_sanitized,
        "imagenes_remotas_bloqueadas": parsed.blocked_remote_images,
        "attachments": saved_attachments,
        "attachments_rechazados": rejected_attachments,
    }
    if uid is not None:
        msg_metadata["imap_uid"] = uid

    message = Message.objects.create(
        organizacion=channel.organizacion,
        conversacion=conversation,
        direccion=Message.Direccion.ENTRANTE,
        tipo=msg_tipo,
        contenido=parsed.body_text or parsed.subject or "(Correo sin cuerpo)",
        media_url=media_url,
        media_mime=media_mime,
        external_message_id=parsed.message_id,
        estado_entrega=Message.EstadoEntrega.RECIBIDO,
        metadata=msg_metadata,
    )
    if saved_attachments:
        from apps.core.storage import sign_inbox_attachment

        for idx, att in enumerate(saved_attachments):
            sig = sign_inbox_attachment(
                mensaje_id=message.id, organizacion_id=channel.organizacion_id, idx=idx
            )
            att["url"] = f"/api/inbox/adjuntos/{message.id}/?idx={idx}&sig={sig}"
        message.media_url = saved_attachments[0]["url"]
        message.metadata = {**msg_metadata, "attachments": saved_attachments}
        message.save(update_fields=["media_url", "metadata"])
    if first_file is not None:
        fname, fbytes, _fmime = first_file
        message.archivo.save(fname, ContentFile(fbytes), save=True)

    conv_meta = dict(conversation.metadata or {})
    conv_meta["normalized_subject"] = parsed.normalized_subject or conv_meta.get(
        "normalized_subject", ""
    )
    conv_meta["last_message_id"] = parsed.message_id
    if parsed.cc:
        conv_meta["email_cc"] = parsed.cc
    refs = list(conv_meta.get("email_references") or [])
    for rid in [*parsed.references, parsed.message_id]:
        if rid and rid not in refs:
            refs.append(rid)
    conv_meta["email_references"] = refs[-20:]

    conversation.no_leidos += 1
    conversation.ultimo_mensaje_texto = (
        f"{parsed.subject}: {parsed.body_text}" if parsed.subject else parsed.body_text
    )[:300]
    conversation.ultimo_mensaje_en = parsed.date
    conversation.ultima_interaccion_entrante_en = parsed.date
    if not conversation.asunto and parsed.subject:
        conversation.asunto = parsed.subject[:200]
    conversation.metadata = conv_meta
    conversation.save(
        update_fields=[
            "no_leidos",
            "ultimo_mensaje_texto",
            "ultimo_mensaje_en",
            "ultima_interaccion_entrante_en",
            "asunto",
            "metadata",
            "actualizado_en",
        ]
    )

    if is_new:
        apply_sla_to_conversation(conversation, base_time=parsed.date)

    if not conversation.asignado_a_id:
        assign_conversation_acd(conversation)

    # Respuesta automática solo si el bot no está pausado y el contacto NO hizo opt-out
    if (
        channel.mensaje_bienvenida
        and not conversation.bienvenida_enviada_en
        and not is_bot_paused(conversation, now=parsed.date)
        and not is_email_opted_out(channel.organizacion_id, parsed.from_email)
    ):
        send_conversation_message(
            conversation,
            contenido=channel.mensaje_bienvenida,
            tipo=Message.TipoMensaje.TEXT,
            es_bot=True,
            metadata={"es_automatico": True, "subject": ensure_reply_subject(parsed.subject)},
            check_window=False,
        )
        conversation.bienvenida_enviada_en = timezone.now()
        conversation.save(update_fields=["bienvenida_enviada_en", "actualizado_en"])

    publish_inbox_event(
        channel.organizacion_id,
        "message.created",
        {
            "conversacion_id": conversation.id,
            "mensaje_id": message.id,
            "canal_id": channel.id,
            "canal_tipo": channel.tipo,
            "direccion": message.direccion,
            "tipo": message.tipo,
            "contenido": message.contenido[:200],
            "asunto": parsed.subject,
            "asignado_a_id": conversation.asignado_a_id,
            "departamento_id": conversation.departamento_id,
            "no_leidos": conversation.no_leidos,
            "es_nueva_conversacion": is_new,
        },
    )
    return EmailIngestResult(
        status="ingested",
        message_id=message.id,
        conversation_id=conversation.id,
    )


# ---------------------------------------------------------------------------
# IMAP / Gmail / Microsoft Graph Sync
# ---------------------------------------------------------------------------


def _connect_imap(account: EmailAccount, *, timeout: float = 15.0):
    if account.imap_use_ssl:
        client = imaplib.IMAP4_SSL(account.imap_host, int(account.imap_port), timeout=timeout)
    else:
        client = imaplib.IMAP4(account.imap_host, int(account.imap_port), timeout=timeout)
    client.login(account.usuario or account.direccion_correo, account.password)
    return client


def fetch_imap_emails(
    account: EmailAccount,
    *,
    imap_factory=None,
    limit: int = 50,
) -> dict:
    """Ejecuta UID FETCH desde `account.last_uid` e ingesta correos nuevos en Inbox."""
    factory = imap_factory or _connect_imap
    ingested = 0
    duplicates = 0
    ignored = 0
    errors = 0
    max_uid = account.last_uid

    conn = None
    try:
        conn = factory(account)
        status_sel, _ = conn.select(account.carpeta or "INBOX", readonly=True)
        if status_sel != "OK":
            raise RuntimeError(f"No se pudo seleccionar la carpeta {account.carpeta}.")

        search_criteria = f"UID {account.last_uid + 1}:*" if account.last_uid > 0 else "ALL"
        status_s, data = conn.uid("SEARCH", None, search_criteria)
        if status_s != "OK":
            raise RuntimeError("Error ejecutando UID SEARCH en servidor IMAP.")

        raw_uids = (data[0] or b"").decode("ascii", errors="ignore").split() if data else []
        uids = sorted(
            [int(u) for u in raw_uids if u.isdigit() and int(u) > account.last_uid]
        )[:limit]

        for uid in uids:
            st_f, msg_data = conn.uid("FETCH", str(uid), "(RFC822)")
            if st_f != "OK" or not msg_data:
                errors += 1
                continue
            raw_bytes = b""
            for item in msg_data:
                if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], (bytes, bytearray)):
                    raw_bytes = bytes(item[1])
                    break
            if not raw_bytes:
                errors += 1
                continue

            res = ingest_raw_email(account, raw_bytes, uid=uid)
            if res.status == "ingested":
                ingested += 1
            elif res.status == "duplicate":
                duplicates += 1
            elif res.status == "ignored":
                ignored += 1
            else:
                errors += 1

            if uid > max_uid:
                max_uid = uid

        now = timezone.now()
        account.last_uid = max_uid
        account.ultimo_sync_en = now
        account.estado = EmailAccount.Estado.CONECTADO
        account.ultimo_error = ""
        account.save(
            update_fields=["last_uid", "ultimo_sync_en", "estado", "ultimo_error", "actualizado_en"]
        )

        account.canal.estado = Channel.EstadoConexion.CONECTADO
        account.canal.ultimo_webhook_en = now
        account.canal.ultimo_error = ""
        account.canal.save(update_fields=["estado", "ultimo_webhook_en", "ultimo_error", "actualizado_en"])

        return {
            "ok": True,
            "ingested": ingested,
            "duplicates": duplicates,
            "ignored": ignored,
            "errors": errors,
            "last_uid": account.last_uid,
        }
    except Exception as exc:
        err_msg = str(exc)
        account.estado = EmailAccount.Estado.ERROR
        account.ultimo_error = err_msg[:1000]
        account.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
        account.canal.estado = Channel.EstadoConexion.ERROR
        account.canal.ultimo_error = err_msg[:1000]
        account.canal.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
        return {
            "ok": False,
            "error": err_msg,
            "ingested": ingested,
            "duplicates": duplicates,
            "ignored": ignored,
            "errors": errors + 1,
            "last_uid": account.last_uid,
        }
    finally:
        if conn is not None:
            try:
                conn.logout()
            except Exception:
                pass


def fetch_gmail_emails(
    account: EmailAccount,
    *,
    http_client: httpx.Client | None = None,
    limit: int = 25,
) -> dict:
    """Sincroniza mensajes entrantes desde Gmail REST API usando OAuth cifrado."""
    token = account.oauth_access_token
    if not token:
        return {"ok": False, "error": "La cuenta de Gmail no tiene token OAuth configurado."}
    if settings.OUTBOUND_MODE != "live" and http_client is None:
        now = timezone.now()
        account.ultimo_sync_en = now
        account.save(update_fields=["ultimo_sync_en", "actualizado_en"])
        return {"ok": True, "captured": True, "ingested": 0, "duplicates": 0, "ignored": 0, "errors": 0}

    headers = {"Authorization": f"Bearer {token}"}
    ingested = duplicates = ignored = errors = 0
    client = http_client or httpx.Client(timeout=15.0)
    try:
        resp = client.get(
            f"{GMAIL_API_BASE}/users/me/messages",
            headers=headers,
            params={"labelIds": account.carpeta or "INBOX", "maxResults": limit},
        )
        resp.raise_for_status()
        items = (resp.json() or {}).get("messages") or []
        for item in items:
            mid = item.get("id")
            if not mid:
                continue
            r_msg = client.get(
                f"{GMAIL_API_BASE}/users/me/messages/{mid}",
                headers=headers,
                params={"format": "raw"},
            )
            r_msg.raise_for_status()
            raw_b64 = (r_msg.json() or {}).get("raw") or ""
            if not raw_b64:
                continue
            padded = raw_b64 + "=" * (-len(raw_b64) % 4)
            raw_bytes = base64.urlsafe_b64decode(padded.encode("ascii"))
            res = ingest_raw_email(account, raw_bytes)
            if res.status == "ingested":
                ingested += 1
            elif res.status == "duplicate":
                duplicates += 1
            elif res.status == "ignored":
                ignored += 1
            else:
                errors += 1
        account.ultimo_sync_en = timezone.now()
        account.estado = EmailAccount.Estado.CONECTADO
        account.ultimo_error = ""
        account.save(update_fields=["ultimo_sync_en", "estado", "ultimo_error", "actualizado_en"])
        return {
            "ok": True,
            "ingested": ingested,
            "duplicates": duplicates,
            "ignored": ignored,
            "errors": errors,
        }
    except Exception as exc:
        account.estado = EmailAccount.Estado.ERROR
        account.ultimo_error = str(exc)[:1000]
        account.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
        return {"ok": False, "error": str(exc), "ingested": ingested}
    finally:
        if http_client is None:
            client.close()


def fetch_graph_emails(
    account: EmailAccount,
    *,
    http_client: httpx.Client | None = None,
    limit: int = 25,
) -> dict:
    """Sincroniza mensajes entrantes desde Microsoft Graph API usando OAuth cifrado."""
    token = account.oauth_access_token
    if not token:
        return {"ok": False, "error": "La cuenta Microsoft Graph no tiene token OAuth configurado."}
    if settings.OUTBOUND_MODE != "live" and http_client is None:
        now = timezone.now()
        account.ultimo_sync_en = now
        account.save(update_fields=["ultimo_sync_en", "actualizado_en"])
        return {"ok": True, "captured": True, "ingested": 0, "duplicates": 0, "ignored": 0, "errors": 0}

    headers = {"Authorization": f"Bearer {token}"}
    ingested = duplicates = ignored = errors = 0
    client = http_client or httpx.Client(timeout=15.0)
    try:
        folder = account.carpeta or "Inbox"
        resp = client.get(
            f"{GRAPH_API_BASE}/me/mailFolders/{folder}/messages",
            headers=headers,
            params={"$top": limit, "$select": "id"},
        )
        resp.raise_for_status()
        items = (resp.json() or {}).get("value") or []
        for item in items:
            mid = item.get("id")
            if not mid:
                continue
            r_raw = client.get(f"{GRAPH_API_BASE}/me/messages/{mid}/$value", headers=headers)
            r_raw.raise_for_status()
            res = ingest_raw_email(account, r_raw.content)
            if res.status == "ingested":
                ingested += 1
            elif res.status == "duplicate":
                duplicates += 1
            elif res.status == "ignored":
                ignored += 1
            else:
                errors += 1
        account.ultimo_sync_en = timezone.now()
        account.estado = EmailAccount.Estado.CONECTADO
        account.ultimo_error = ""
        account.save(update_fields=["ultimo_sync_en", "estado", "ultimo_error", "actualizado_en"])
        return {
            "ok": True,
            "ingested": ingested,
            "duplicates": duplicates,
            "ignored": ignored,
            "errors": errors,
        }
    except Exception as exc:
        account.estado = EmailAccount.Estado.ERROR
        account.ultimo_error = str(exc)[:1000]
        account.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
        return {"ok": False, "error": str(exc), "ingested": ingested}
    finally:
        if http_client is None:
            client.close()


def sync_email_account(account: EmailAccount, *, imap_factory=None, http_client=None) -> dict:
    if account.proveedor == EmailAccount.Proveedor.GMAIL:
        return fetch_gmail_emails(account, http_client=http_client)
    if account.proveedor == EmailAccount.Proveedor.GRAPH:
        return fetch_graph_emails(account, http_client=http_client)
    return fetch_imap_emails(account, imap_factory=imap_factory)


# ---------------------------------------------------------------------------
# OAuth 2.0 Flow (Gmail & Microsoft Graph) with encrypted state & minimal scopes
# ---------------------------------------------------------------------------


def build_oauth_authorize_url(account: EmailAccount, *, redirect_uri: str) -> dict:
    if account.proveedor not in (EmailAccount.Proveedor.GMAIL, EmailAccount.Proveedor.GRAPH):
        raise ValueError("El flujo OAuth solo aplica a cuentas Gmail o Microsoft Graph.")
    if not account.oauth_client_id:
        raise ValueError("Debes configurar oauth_client_id antes de iniciar OAuth.")

    state = secrets.token_urlsafe(32)
    account.oauth_state = state
    account.oauth_state_expires_at = timezone.now() + timedelta(minutes=15)
    account.estado = EmailAccount.Estado.PENDIENTE_OAUTH
    account.save(
        update_fields=["_oauth_state_enc", "oauth_state_expires_at", "estado", "actualizado_en"]
    )

    if account.proveedor == EmailAccount.Proveedor.GMAIL:
        scopes = account.oauth_scopes or GMAIL_DEFAULT_SCOPES
        params = {
            "client_id": account.oauth_client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": scopes,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        url = f"{GMAIL_AUTH_URL}?{urlencode(params)}"
    else:
        scopes = account.oauth_scopes or GRAPH_DEFAULT_SCOPES
        tenant = account.oauth_tenant_id or "common"
        params = {
            "client_id": account.oauth_client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "response_mode": "query",
            "scope": scopes,
            "state": state,
        }
        url = f"{GRAPH_AUTH_URL_TPL.format(tenant=tenant)}?{urlencode(params)}"

    return {
        "authorization_url": url,
        "state": state,
        "scopes": scopes,
        "expires_at": account.oauth_state_expires_at.isoformat(),
    }


def complete_oauth_callback(
    account: EmailAccount,
    *,
    code: str,
    state: str,
    redirect_uri: str,
    http_client: httpx.Client | None = None,
) -> dict:
    stored_state = account.oauth_state
    if not stored_state or not state or not hmac.compare_digest(stored_state, state):
        raise ValueError("El parámetro state de OAuth es inválido o no coincide.")
    if account.oauth_state_expires_at and account.oauth_state_expires_at < timezone.now():
        raise ValueError("La solicitud de autorización OAuth ha expirado. Inicia el flujo de nuevo.")

    if settings.OUTBOUND_MODE != "live" and http_client is None:
        access_token = f"oauth_cap_{account.proveedor}_{secrets.token_hex(16)}"
        refresh_token = f"oauth_ref_{account.proveedor}_{secrets.token_hex(16)}"
        expires_in = 3600
    else:
        token_url = (
            GMAIL_TOKEN_URL
            if account.proveedor == EmailAccount.Proveedor.GMAIL
            else GRAPH_TOKEN_URL_TPL.format(tenant=account.oauth_tenant_id or "common")
        )
        form = {
            "client_id": account.oauth_client_id,
            "client_secret": account.oauth_client_secret,
            "code": code,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
        client = http_client or httpx.Client(timeout=15.0)
        try:
            resp = client.post(token_url, data=form)
            resp.raise_for_status()
            token_data = resp.json()
        finally:
            if http_client is None:
                client.close()
        access_token = str(token_data.get("access_token") or "")
        refresh_token = str(token_data.get("refresh_token") or "")
        expires_in = int(token_data.get("expires_in") or 3600)
        if not access_token:
            raise ValueError("El proveedor OAuth no devolvió un access_token válido.")

    account.oauth_access_token = access_token
    if refresh_token:
        account.oauth_refresh_token = refresh_token
    account.oauth_token_expires_at = timezone.now() + timedelta(seconds=expires_in)
    account.oauth_state = ""
    account.oauth_state_expires_at = None
    account.estado = EmailAccount.Estado.CONECTADO
    account.ultimo_error = ""
    account.save(
        update_fields=[
            "_oauth_access_token_enc",
            "_oauth_refresh_token_enc",
            "oauth_token_expires_at",
            "_oauth_state_enc",
            "oauth_state_expires_at",
            "estado",
            "ultimo_error",
            "actualizado_en",
        ]
    )
    account.canal.estado = Channel.EstadoConexion.CONECTADO
    account.canal.ultimo_error = ""
    account.canal.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
    return {
        "ok": True,
        "estado": account.estado,
        "modo": settings.OUTBOUND_MODE,
        "oauth_token_expires_at": account.oauth_token_expires_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Connection Test (Sin guardar mensajes)
# ---------------------------------------------------------------------------


def test_email_account_connection(
    account: EmailAccount,
    *,
    probe_network: bool | None = None,
    imap_factory=None,
    smtp_factory=None,
    http_client: httpx.Client | None = None,
) -> dict:
    """Prueba la conexión de una cuenta de correo SIN guardar mensajes."""
    if not account.direccion_correo:
        return {
            "ok": False,
            "modo": settings.OUTBOUND_MODE,
            "estado": EmailAccount.Estado.ERROR,
            "detalle": "Falta la dirección de correo de la cuenta.",
        }

    should_probe = (settings.OUTBOUND_MODE == "live") if probe_network is None else probe_network

    if account.proveedor == EmailAccount.Proveedor.IMAP_SMTP:
        missing = []
        if not account.imap_host:
            missing.append("imap_host")
        if not account.smtp_host:
            missing.append("smtp_host")
        if not (account.usuario or account.direccion_correo):
            missing.append("usuario")
        if not account.password:
            missing.append("password")
        if missing:
            return {
                "ok": False,
                "modo": settings.OUTBOUND_MODE,
                "estado": EmailAccount.Estado.ERROR,
                "detalle": f"Faltan datos obligatorios IMAP/SMTP: {', '.join(missing)}.",
            }

        if not should_probe:
            account.estado = EmailAccount.Estado.CONECTADO
            account.ultimo_error = ""
            account.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            account.canal.estado = Channel.EstadoConexion.CONECTADO
            account.canal.save(update_fields=["estado", "actualizado_en"])
            return {
                "ok": True,
                "modo": settings.OUTBOUND_MODE,
                "estado": account.estado,
                "detalle": "Configuración IMAP/SMTP validada en modo captura (sin conexión externa ni guardado de mensajes).",
                "datos": {
                    "imap": f"{account.imap_host}:{account.imap_port}",
                    "smtp": f"{account.smtp_host}:{account.smtp_port}",
                    "carpeta": account.carpeta,
                },
            }

        # Prueba real IMAP + SMTP (sin guardar ningún mensaje)
        imap_conn = None
        smtp_conn = None
        try:
            imap_conn = (imap_factory or _connect_imap)(account)
            st_sel, _ = imap_conn.select(account.carpeta or "INBOX", readonly=True)
            if st_sel != "OK":
                raise RuntimeError(f"Carpeta IMAP no accesible: {account.carpeta}")
            imap_conn.noop()

            smtp_conn = (smtp_factory or _connect_smtp)(account)
            smtp_conn.noop()

            account.estado = EmailAccount.Estado.CONECTADO
            account.ultimo_error = ""
            account.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            account.canal.estado = Channel.EstadoConexion.CONECTADO
            account.canal.ultimo_error = ""
            account.canal.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            return {
                "ok": True,
                "modo": settings.OUTBOUND_MODE,
                "estado": account.estado,
                "detalle": "Conexión IMAP y SMTP verificada correctamente (sin guardar mensajes).",
                "datos": {
                    "imap_ok": True,
                    "smtp_ok": True,
                    "carpeta": account.carpeta,
                },
            }
        except Exception as exc:
            err = str(exc)
            account.estado = EmailAccount.Estado.ERROR
            account.ultimo_error = err[:1000]
            account.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            account.canal.estado = Channel.EstadoConexion.ERROR
            account.canal.ultimo_error = err[:1000]
            account.canal.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
            return {
                "ok": False,
                "modo": settings.OUTBOUND_MODE,
                "estado": account.estado,
                "detalle": f"Error al probar conexión IMAP/SMTP: {err}",
            }
        finally:
            if imap_conn is not None:
                try:
                    imap_conn.logout()
                except Exception:
                    pass
            if smtp_conn is not None:
                try:
                    smtp_conn.quit()
                except Exception:
                    pass

    # Proveedores OAuth (Gmail / Microsoft Graph)
    if not account.oauth_access_token:
        return {
            "ok": False,
            "modo": settings.OUTBOUND_MODE,
            "estado": EmailAccount.Estado.PENDIENTE_OAUTH,
            "detalle": "La cuenta requiere completar la autorización OAuth 2.0.",
        }

    if not should_probe:
        account.estado = EmailAccount.Estado.CONECTADO
        account.ultimo_error = ""
        account.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
        account.canal.estado = Channel.EstadoConexion.CONECTADO
        account.canal.save(update_fields=["estado", "actualizado_en"])
        return {
            "ok": True,
            "modo": settings.OUTBOUND_MODE,
            "estado": account.estado,
            "detalle": f"Credenciales OAuth de {account.get_proveedor_display()} validadas en modo captura.",
            "datos": {"proveedor": account.proveedor, "direccion_correo": account.direccion_correo},
        }

    profile_url = (
        f"{GMAIL_API_BASE}/users/me/profile"
        if account.proveedor == EmailAccount.Proveedor.GMAIL
        else f"{GRAPH_API_BASE}/me"
    )
    client = http_client or httpx.Client(timeout=10.0)
    try:
        resp = client.get(profile_url, headers={"Authorization": f"Bearer {account.oauth_access_token}"})
        resp.raise_for_status()
        account.estado = EmailAccount.Estado.CONECTADO
        account.ultimo_error = ""
        account.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
        return {
            "ok": True,
            "modo": settings.OUTBOUND_MODE,
            "estado": account.estado,
            "detalle": f"Conexión OAuth verificada con {account.get_proveedor_display()}.",
            "datos": resp.json() if resp.content else {},
        }
    except Exception as exc:
        account.estado = EmailAccount.Estado.ERROR
        account.ultimo_error = str(exc)[:1000]
        account.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
        return {
            "ok": False,
            "modo": settings.OUTBOUND_MODE,
            "estado": account.estado,
            "detalle": f"Error verificando conexión OAuth: {exc}",
        }
    finally:
        if http_client is None:
            client.close()


test_email_account_connection.__test__ = False


# ---------------------------------------------------------------------------
# Outbound Email (SMTP / Gmail / Graph) with Threading, Unsubscribe & Captura
# ---------------------------------------------------------------------------


def _connect_smtp(account: EmailAccount, *, timeout: float = 15.0):
    if account.smtp_use_ssl:
        client = smtplib.SMTP_SSL(account.smtp_host, int(account.smtp_port), timeout=timeout)
    else:
        client = smtplib.SMTP(account.smtp_host, int(account.smtp_port), timeout=timeout)
        client.ehlo()
        if account.smtp_use_tls:
            client.starttls()
            client.ehlo()
    user = account.usuario or account.direccion_correo
    if user and account.password:
        client.login(user, account.password)
    return client


def _count_today_sent(channel: Channel) -> int:
    start_of_day = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return OutboundCapture.objects.filter(
        canal=channel,
        creado_en__gte=start_of_day,
        estado__in=[OutboundCapture.Estado.CAPTURADO, OutboundCapture.Estado.ENVIADO],
    ).count()


def _parse_address_list(raw) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    return [x.strip() for x in str(raw).split(",") if x.strip()]


def _build_outbound_mime(
    *,
    account: EmailAccount,
    recipient: str,
    subject: str,
    body_text: str,
    body_html: str = "",
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    in_reply_to: str = "",
    references: list[str] | None = None,
    unsubscribe_url: str = "",
    attachments: list[tuple[str, bytes, str]] | None = None,
) -> tuple[EmailMessage, str]:
    domain = (account.direccion_correo.split("@")[-1] if "@" in account.direccion_correo else "crm.local")
    msg_id = make_msgid(domain=domain)

    msg = EmailMessage()
    msg["Message-ID"] = msg_id
    msg["From"] = (
        formataddr((account.nombre_remitente, account.direccion_correo))
        if account.nombre_remitente
        else account.direccion_correo
    )
    msg["To"] = recipient
    if cc:
        msg["Cc"] = ", ".join(cc)
    if bcc:
        msg["Bcc"] = ", ".join(bcc)
    msg["Subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    refs = [r for r in (references or []) if r]
    if in_reply_to and in_reply_to not in refs:
        refs.append(in_reply_to)
    if refs:
        msg["References"] = " ".join(refs)
    if unsubscribe_url:
        msg["List-Unsubscribe"] = f"<{unsubscribe_url}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"

    msg.set_content(body_text or "")
    if body_html:
        msg.add_alternative(body_html, subtype="html")

    for fname, data, mime in attachments or []:
        maintype, _, subtype = (mime or "application/octet-stream").partition("/")
        msg.add_attachment(
            data,
            maintype=maintype or "application",
            subtype=subtype or "octet-stream",
            filename=fname,
        )

    return msg, msg_id


def send_email_outbound(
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
    smtp_factory=None,
    retry_delays: tuple[float, ...] = (0.5, 1.5, 3.0),
):
    """Envía o captura un correo electrónico respetando hilos, bajas, límite diario y OUTBOUND_MODE."""
    from apps.channels.adapters import OutboundResult
    from apps.inbox.models import Conversation, Message

    meta = dict(metadata or {})
    account = EmailAccount.objects.filter(canal=channel).first()
    if not account:
        return OutboundResult(
            success=False,
            captured=False,
            error="Este canal de correo no tiene una cuenta EmailAccount configurada.",
        )

    is_automated = bool(meta.get("es_automatico") or meta.get("es_campana"))
    if is_automated and is_email_opted_out(channel.organizacion_id, recipient):
        err = "Envío bloqueado: el contacto revocó el consentimiento por Habeas Data (Opt-Out)."
        capture = OutboundCapture.objects.create(
            organizacion=channel.organizacion,
            canal=channel,
            modo=OutboundCapture.Modo.CAPTURA if settings.OUTBOUND_MODE != "live" else OutboundCapture.Modo.LIVE,
            destinatario=recipient,
            tipo_mensaje=message_type,
            endpoint_url=f"email://{account.proveedor}/{account.direccion_correo}",
            payload={"blocked_opt_out": True, "to": recipient, "reason": err},
            estado=OutboundCapture.Estado.ERROR,
            error=err,
            conversacion_id_ref=conversacion_id,
            mensaje_id_ref=mensaje_id,
        )
        return OutboundResult(success=False, captured=False, capture_id=capture.id, error=err)

    # Límite diario por cuenta
    if account.limite_diario > 0 and _count_today_sent(channel) >= account.limite_diario:
        err = f"Se alcanzó el límite diario de envíos ({account.limite_diario}) para {account.direccion_correo}."
        capture = OutboundCapture.objects.create(
            organizacion=channel.organizacion,
            canal=channel,
            modo=OutboundCapture.Modo.CAPTURA if settings.OUTBOUND_MODE != "live" else OutboundCapture.Modo.LIVE,
            destinatario=recipient,
            tipo_mensaje=message_type,
            endpoint_url=f"email://{account.proveedor}/{account.direccion_correo}",
            payload={"rate_limited": True, "limite_diario": account.limite_diario},
            estado=OutboundCapture.Estado.ERROR,
            error=err,
            conversacion_id_ref=conversacion_id,
            mensaje_id_ref=mensaje_id,
        )
        return OutboundResult(success=False, captured=False, capture_id=capture.id, error=err)

    # Resolver cabeceras de hilo desde la conversación
    conv = (
        Conversation.objects.select_related("departamento")
        .filter(id=conversacion_id)
        .first()
        if conversacion_id
        else None
    )
    in_reply_to = str(meta.get("in_reply_to") or "").strip()
    references = list(meta.get("references") or [])
    subject = str(meta.get("subject") or "").strip()
    cc = _parse_address_list(meta.get("cc"))
    bcc = _parse_address_list(meta.get("bcc"))

    if conv is not None:
        if not subject:
            subject = ensure_reply_subject(conv.asunto)
        if not in_reply_to:
            prev_msg = (
                Message.objects.filter(conversacion=conv)
                .exclude(id=mensaje_id)
                .exclude(external_message_id="")
                .order_by("-id")
                .first()
            )
            if prev_msg and prev_msg.external_message_id:
                in_reply_to = prev_msg.external_message_id
        if not references:
            references = list((conv.metadata or {}).get("email_references") or [])
            if in_reply_to and in_reply_to not in references:
                references.append(in_reply_to)
    elif not subject:
        subject = "Mensaje desde CRM"

    # Aplicar plantilla si se indica `template_id`
    body_text = content or ""
    body_html = str(meta.get("body_html") or "")
    template_id = meta.get("template_id")
    if template_id:
        tpl = EmailTemplate.objects.filter(
            id=template_id, organizacion=channel.organizacion, activo=True
        ).first()
        if tpl:
            ctx = {
                "nombre": (conv.contacto_nombre if conv else "") or recipient.split("@")[0],
                "correo": recipient,
                "organizacion": channel.organizacion.nombre,
                "asunto": subject,
                **{k: str(v) for k, v in (meta.get("template_vars") or {}).items()},
            }
            rendered = render_email_template(tpl, ctx)
            if not meta.get("subject") and not (conv and conv.asunto) and rendered["asunto"]:
                subject = rendered["asunto"]
            if not body_text.strip():
                body_text = rendered["cuerpo_texto"]
            if not body_html and rendered["cuerpo_html"]:
                body_html = rendered["cuerpo_html"]

    # Agregar firma de cuenta si no se incluyó ya
    if account.firma_texto and account.firma_texto.strip() not in body_text:
        body_text = f"{body_text.rstrip()}\n\n--\n{account.firma_texto.strip()}" if body_text else account.firma_texto.strip()
    if account.firma_html and not body_html:
        body_html = (
            f"<div>{html.escape(content or '').replace(chr(10), '<br/>')}</div>"
            f"<br/><div>{account.firma_html}</div>"
        )

    # Adjunto de Message.archivo si existe
    mime_attachments: list[tuple[str, bytes, str]] = []
    attachments_summary: list[dict] = []
    msg_obj = Message.objects.filter(id=mensaje_id).first() if mensaje_id else None
    if msg_obj and msg_obj.archivo:
        try:
            msg_obj.archivo.open("rb")
            raw_att = msg_obj.archivo.read()
            msg_obj.archivo.close()
            fname = Path(msg_obj.archivo.name).name
            fmime = msg_obj.media_mime or "application/octet-stream"
            ok_att, err_att = validate_email_attachment_bytes(fname, fmime, raw_att)
            if ok_att:
                mime_attachments.append((fname, raw_att, fmime))
                attachments_summary.append({"filename": fname, "mime": fmime, "size": len(raw_att)})
        except Exception:
            pass

    # Cabecera List-Unsubscribe (baja de un clic)
    unsub_token = make_unsubscribe_token(channel.organizacion_id, recipient, channel.id)
    base_public = (
        getattr(settings, "PUBLIC_BASE_URL", "") or "http://localhost:8000"
    ).rstrip("/")
    unsubscribe_url = f"{base_public}/api/channels/correo/baja/{unsub_token}/"

    mime_msg, generated_msg_id = _build_outbound_mime(
        account=account,
        recipient=recipient,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        cc=cc,
        bcc=bcc,
        in_reply_to=in_reply_to,
        references=references,
        unsubscribe_url=unsubscribe_url,
        attachments=mime_attachments,
    )

    payload_snapshot = {
        "proveedor": account.proveedor,
        "from": mime_msg["From"],
        "to": recipient,
        "cc": cc,
        "bcc": bcc,
        "subject": subject,
        "message_id": generated_msg_id,
        "in_reply_to": in_reply_to,
        "references": references,
        "list_unsubscribe": mime_msg["List-Unsubscribe"],
        "list_unsubscribe_post": mime_msg["List-Unsubscribe-Post"],
        "body_text": body_text,
        "body_html": body_html,
        "attachments": attachments_summary,
    }
    endpoint = f"email://{account.proveedor}/{account.smtp_host or account.direccion_correo}"

    # Persistir cabeceras de correo en Message.metadata (y sincronizar dict en memoria del llamador)
    email_headers_meta = {
        "message_id": generated_msg_id,
        "in_reply_to": in_reply_to,
        "references": references,
        "subject": subject,
        "cc": cc,
        "bcc": bcc,
        "list_unsubscribe": unsubscribe_url,
        "attachments": attachments_summary,
    }
    if isinstance(metadata, dict):
        metadata.update(email_headers_meta)
    if msg_obj is not None:
        updated_meta = dict(msg_obj.metadata or {})
        updated_meta.update(email_headers_meta)
        msg_obj.metadata = updated_meta
        msg_obj.save(update_fields=["metadata"])

    if conv is not None:
        conv_meta = dict(conv.metadata or {})
        refs_conv = list(conv_meta.get("email_references") or [])
        if generated_msg_id not in refs_conv:
            refs_conv.append(generated_msg_id)
        conv_meta["email_references"] = refs_conv[-20:]
        conv_meta["last_message_id"] = generated_msg_id
        conv.metadata = conv_meta
        conv.save(update_fields=["metadata", "actualizado_en"])

    # MODO CAPTURA: guarda en OutboundCapture y NO abre conexión SMTP ni API
    if settings.OUTBOUND_MODE != "live":
        sim_response = {
            "captured": True,
            "mode": settings.OUTBOUND_MODE,
            "external_message_id": generated_msg_id,
            "smtp_opened": False,
        }
        capture = OutboundCapture.objects.create(
            organizacion=channel.organizacion,
            canal=channel,
            modo=OutboundCapture.Modo.CAPTURA,
            destinatario=recipient,
            tipo_mensaje=message_type,
            endpoint_url=endpoint,
            payload=payload_snapshot,
            respuesta_simulada=sim_response,
            external_message_id=generated_msg_id,
            estado=OutboundCapture.Estado.CAPTURADO,
            conversacion_id_ref=conversacion_id,
            mensaje_id_ref=mensaje_id,
        )
        return OutboundResult(
            success=True,
            captured=True,
            external_message_id=generated_msg_id,
            capture_id=capture.id,
            raw_response=sim_response,
        )

    # MODO LIVE: reintentos con espera creciente
    last_error = ""
    attempts = max(1, len(retry_delays) + 1)
    for attempt in range(attempts):
        try:
            if account.proveedor == EmailAccount.Proveedor.GMAIL:
                raw_b64 = base64.urlsafe_b64encode(mime_msg.as_bytes()).decode("ascii")
                client = http_client or httpx.Client(timeout=15.0)
                try:
                    resp = client.post(
                        f"{GMAIL_API_BASE}/users/me/messages/send",
                        headers={"Authorization": f"Bearer {account.oauth_access_token}"},
                        json={"raw": raw_b64},
                    )
                    resp.raise_for_status()
                    resp_data = resp.json() if resp.content else {}
                finally:
                    if http_client is None:
                        client.close()
            elif account.proveedor == EmailAccount.Proveedor.GRAPH:
                graph_payload = {
                    "message": {
                        "subject": subject,
                        "body": {
                            "contentType": "HTML" if body_html else "Text",
                            "content": body_html or body_text,
                        },
                        "toRecipients": [{"emailAddress": {"address": recipient}}],
                        "ccRecipients": [{"emailAddress": {"address": a}} for a in cc],
                        "bccRecipients": [{"emailAddress": {"address": a}} for a in bcc],
                        "internetMessageHeaders": [
                            {"name": "List-Unsubscribe", "value": mime_msg["List-Unsubscribe"]},
                            *(
                                [{"name": "In-Reply-To", "value": in_reply_to}]
                                if in_reply_to
                                else []
                            ),
                        ],
                    },
                    "saveToSentItems": True,
                }
                client = http_client or httpx.Client(timeout=15.0)
                try:
                    resp = client.post(
                        f"{GRAPH_API_BASE}/me/sendMail",
                        headers={"Authorization": f"Bearer {account.oauth_access_token}"},
                        json=graph_payload,
                    )
                    resp.raise_for_status()
                    resp_data = {"status_code": resp.status_code}
                finally:
                    if http_client is None:
                        client.close()
            else:
                smtp_conn = (smtp_factory or _connect_smtp)(account)
                try:
                    all_rcpts = [recipient, *cc, *bcc]
                    smtp_conn.send_message(mime_msg, from_addr=account.direccion_correo, to_addrs=all_rcpts)
                finally:
                    try:
                        smtp_conn.quit()
                    except Exception:
                        pass
                resp_data = {"smtp_sent": True, "message_id": generated_msg_id}

            capture = OutboundCapture.objects.create(
                organizacion=channel.organizacion,
                canal=channel,
                modo=OutboundCapture.Modo.LIVE,
                destinatario=recipient,
                tipo_mensaje=message_type,
                endpoint_url=endpoint,
                payload=payload_snapshot,
                respuesta_simulada=resp_data,
                external_message_id=generated_msg_id,
                estado=OutboundCapture.Estado.ENVIADO,
                conversacion_id_ref=conversacion_id,
                mensaje_id_ref=mensaje_id,
            )
            return OutboundResult(
                success=True,
                captured=False,
                external_message_id=generated_msg_id,
                capture_id=capture.id,
                raw_response=resp_data,
            )
        except Exception as exc:
            last_error = str(exc)
            if attempt < len(retry_delays) and retry_delays[attempt] > 0:
                time.sleep(retry_delays[attempt])

    capture = OutboundCapture.objects.create(
        organizacion=channel.organizacion,
        canal=channel,
        modo=OutboundCapture.Modo.LIVE,
        destinatario=recipient,
        tipo_mensaje=message_type,
        endpoint_url=endpoint,
        payload=payload_snapshot,
        estado=OutboundCapture.Estado.ERROR,
        error=last_error[:1000],
        conversacion_id_ref=conversacion_id,
        mensaje_id_ref=mensaje_id,
    )
    return OutboundResult(
        success=False,
        captured=False,
        capture_id=capture.id,
        error=last_error,
    )
