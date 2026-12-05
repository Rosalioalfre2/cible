from pathlib import Path

from django.conf import settings
from PIL import Image
from rest_framework import serializers

DEFAULT_MAX_WEBHOOK_BODY_BYTES = 1 * 1024 * 1024  # 1 MB
MAX_MEDIA_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_MEDIA_FILE_BYTES = 16 * 1024 * 1024  # 16 MB
MAX_EMAIL_MESSAGE_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_EMAIL_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_IMAGE_FORMATS = {"PNG", "JPEG", "WEBP"}
ALLOWED_EXTENSIONS_BY_MIME: dict[str, set[str]] = {
    "image/png": {".png"},
    "image/jpeg": {".jpg", ".jpeg"},
    "image/webp": {".webp"},
    "audio/ogg": {".ogg", ".oga", ".opus"},
    "audio/mpeg": {".mp3"},
    "audio/mp4": {".m4a", ".mp4"},
    "audio/wav": {".wav"},
    "audio/webm": {".webm"},
    "video/mp4": {".mp4"},
    "video/webm": {".webm"},
    "application/pdf": {".pdf"},
    "text/plain": {".txt"},
    "text/csv": {".csv"},
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": {".docx"},
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {".xlsx"},
}

FORBIDDEN_EXTENSIONS = {
    ".svg",
    ".html",
    ".htm",
    ".js",
    ".mjs",
    ".exe",
    ".sh",
    ".bat",
    ".cmd",
    ".php",
    ".py",
    ".rb",
    ".jar",
    ".msi",
}


def get_max_webhook_body_bytes() -> int:
    return int(getattr(settings, "WEBHOOK_MAX_BODY_BYTES", DEFAULT_MAX_WEBHOOK_BODY_BYTES))


def check_webhook_body_size(request) -> tuple[bool, int, int]:
    """Verifica el límite de tamaño del cuerpo del webhook antes de parsear JSON.

    Retorna `(es_valido, tamano_actual, limite)`.
    """
    limit = get_max_webhook_body_bytes()
    content_length = request.META.get("CONTENT_LENGTH")
    if content_length:
        try:
            declared = int(content_length)
            if declared > limit:
                return False, declared, limit
        except (TypeError, ValueError):
            pass
    raw_len = len(request.body or b"")
    return raw_len <= limit, raw_len, limit


def validate_safe_media_upload(file_obj):
    """Valida tipo MIME, extensión, tamaño y firma mágica de archivos multimedia subidos."""
    if not file_obj:
        return file_obj

    filename = getattr(file_obj, "name", "") or ""
    ext = Path(filename).suffix.lower()
    if ext in FORBIDDEN_EXTENSIONS:
        raise serializers.ValidationError(
            "Tipo de archivo no permitido por seguridad (no se permiten SVG, HTML ni ejecutables)."
        )

    content_type = (getattr(file_obj, "content_type", "") or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_EXTENSIONS_BY_MIME:
        raise serializers.ValidationError(
            f"Tipo de archivo no permitido ({content_type or 'desconocido'}). "
            "Usa PNG, JPG, WEBP, PDF, audio, video o documentos de oficina."
        )

    if ext and ext not in ALLOWED_EXTENSIONS_BY_MIME[content_type]:
        raise serializers.ValidationError(
            "La extensión del archivo no coincide con su tipo de contenido."
        )

    is_image = content_type.startswith("image/")
    max_bytes = MAX_MEDIA_IMAGE_BYTES if is_image else MAX_MEDIA_FILE_BYTES
    if file_obj.size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise serializers.ValidationError(f"El archivo no puede superar los {max_mb} MB.")

    # Verificación de firma mágica / integridad
    if is_image:
        try:
            file_obj.seek(0)
            with Image.open(file_obj) as img:
                img.verify()
                fmt = (img.format or "").upper()
                if fmt not in ALLOWED_IMAGE_FORMATS:
                    raise serializers.ValidationError(
                        "Formato de imagen no permitido. Usa PNG, JPG o WEBP (no se permite SVG)."
                    )
            file_obj.seek(0)
        except serializers.ValidationError:
            raise
        except Exception:
            raise serializers.ValidationError("El archivo seleccionado no es una imagen válida.") from None
    else:
        file_obj.seek(0)
        head = file_obj.read(16)
        file_obj.seek(0)
        if content_type == "application/pdf" and not head.startswith(b"%PDF-"):
            raise serializers.ValidationError("El archivo PDF está dañado o no es válido.")
        if content_type in (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ) and not head.startswith(b"PK\x03\x04"):
            raise serializers.ValidationError("El documento de oficina no tiene un formato válido.")
        if content_type == "audio/ogg" and not head.startswith(b"OggS"):
            raise serializers.ValidationError("El archivo de audio OGG no es válido.")
        if content_type == "audio/wav" and not (head.startswith(b"RIFF") and b"WAVE" in head):
            raise serializers.ValidationError("El archivo de audio WAV no es válido.")
        if content_type in ("audio/webm", "video/webm") and not head.startswith(b"\x1a\x45\xdf\xa3"):
            raise serializers.ValidationError("El archivo WebM no es válido.")
        if content_type in ("video/mp4", "audio/mp4") and b"ftyp" not in head:
            raise serializers.ValidationError("El archivo MP4 no es válido.")

    return file_obj


def validate_email_attachment_bytes(
    filename: str, content_type: str, data: bytes
) -> tuple[bool, str]:
    """Valida un adjunto entrante/saliente de correo por extensión, MIME, tamaño y firma."""
    clean_name = Path(filename or "adjunto").name
    ext = Path(clean_name).suffix.lower()
    if ext in FORBIDDEN_EXTENSIONS:
        return False, f"Extensión prohibida por seguridad: {ext}"

    mime = (content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_EXTENSIONS_BY_MIME:
        return False, f"Tipo MIME no permitido: {mime or 'desconocido'}"

    if ext and ext not in ALLOWED_EXTENSIONS_BY_MIME[mime]:
        return False, f"La extensión {ext} no coincide con el tipo {mime}"

    max_bytes = MAX_MEDIA_IMAGE_BYTES if mime.startswith("image/") else MAX_EMAIL_ATTACHMENT_BYTES
    if len(data) > max_bytes:
        return False, f"Adjunto excede el tamaño máximo permitido ({max_bytes // (1024 * 1024)} MB)"

    if mime == "application/pdf" and not data[:5].startswith(b"%PDF-"):
        return False, "Firma PDF inválida"
    if mime in (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ) and not data[:4].startswith(b"PK\x03\x04"):
        return False, "Firma de documento Office inválida"

    return True, ""
