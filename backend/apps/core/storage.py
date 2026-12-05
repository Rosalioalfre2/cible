"""Rutas `upload_to` prefijadas por organización y firmas temporales para adjuntos privados."""

import os
import re
from pathlib import Path

from django.core import signing
from django.utils import timezone

INBOX_ATTACHMENT_SIGNER_SALT = "cible-inbox-attachment-v1"
INBOX_ATTACHMENT_MAX_AGE_SECONDS = 3600


def _clean_filename(filename: str) -> str:
    base = Path(os.path.basename(filename or "archivo")).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:120]
    return cleaned or "archivo"


def org_branding_upload_to(instance, filename: str) -> str:
    org_part = f"org_{instance.pk}" if getattr(instance, "pk", None) else "org_tmp"
    return f"{org_part}/branding/{_clean_filename(filename)}"


def org_avatar_upload_to(instance, filename: str) -> str:
    org_id = getattr(instance, "organizacion_id", None)
    org_part = f"org_{org_id}" if org_id else "platform"
    return f"{org_part}/avatars/{_clean_filename(filename)}"


def org_inbox_attachment_upload_to(instance, filename: str) -> str:
    org_id = getattr(instance, "organizacion_id", None) or "sin_org"
    now = timezone.now()
    return f"org_{org_id}/inbox/attachments/{now:%Y/%m}/{_clean_filename(filename)}"


def org_social_attachment_upload_to(instance, filename: str) -> str:
    org_id = getattr(instance, "organizacion_id", None) or "sin_org"
    now = timezone.now()
    return f"org_{org_id}/social/{now:%Y/%m}/{_clean_filename(filename)}"


def is_private_media_path(rel_path: str) -> bool:
    """Detecta si una ruta relativa en `media/` corresponde a adjuntos privados de inbox/correo."""
    normalized = (rel_path or "").lstrip("/")
    if normalized.startswith("inbox/attachments/"):
        return True
    parts = normalized.split("/")
    if len(parts) >= 3 and parts[0].startswith("org_") and parts[1] == "inbox" and parts[2] == "attachments":
        return True
    return False


def sign_inbox_attachment(
    *, mensaje_id: int, organizacion_id: int, idx: int | None = None
) -> str:
    """Genera una firma temporal ligada al mensaje, su organización y el índice de adjunto."""
    payload: dict = {"m": int(mensaje_id), "o": int(organizacion_id)}
    if idx is not None:
        payload["i"] = int(idx)
    return signing.dumps(payload, salt=INBOX_ATTACHMENT_SIGNER_SALT)


def verify_inbox_attachment_signature(
    token: str,
    *,
    mensaje_id: int,
    organizacion_id: int,
    idx: int | None = None,
    max_age: int = INBOX_ATTACHMENT_MAX_AGE_SECONDS,
) -> bool:
    """Valida firma temporal y correspondencia estricta de mensaje, organización e índice."""
    if not token:
        return False
    try:
        data = signing.loads(token, salt=INBOX_ATTACHMENT_SIGNER_SALT, max_age=max_age)
    except (signing.BadSignature, signing.SignatureExpired):
        return False
    if not isinstance(data, dict):
        return False
    if data.get("m") != int(mensaje_id) or data.get("o") != int(organizacion_id):
        return False
    if idx is None:
        return "i" not in data
    return data.get("i") == int(idx)
