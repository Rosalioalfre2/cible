from PIL import Image
from rest_framework import serializers

ALLOWED_IMAGE_FORMATS = {"PNG", "JPEG", "WEBP", "ICO"}
MAX_IMAGE_SIZE_BYTES = 2 * 1024 * 1024  # 2 MB


def validate_safe_image(file_obj):
    if not file_obj:
        return file_obj
    if file_obj.size > MAX_IMAGE_SIZE_BYTES:
        raise serializers.ValidationError("La imagen no puede superar los 2 MB.")
    try:
        file_obj.seek(0)
        with Image.open(file_obj) as img:
            img.verify()
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise serializers.ValidationError(
                    "Formato no permitido. Usa PNG, JPG, WEBP o ICO (no se permite SVG)."
                )
        file_obj.seek(0)
    except serializers.ValidationError:
        raise
    except Exception:
        raise serializers.ValidationError("El archivo seleccionado no es una imagen válida.") from None
    return file_obj
