import re
from datetime import date, datetime

from django.core.validators import URLValidator, validate_email
from rest_framework import serializers

from apps.contacts.models import CustomFieldDefinition

PHONE_RE = re.compile(r"^[+\d][\d\s\-()]{5,30}$")


def parse_flexible_date(value) -> date:
    """Acepta fechas ISO (YYYY-MM-DD) y formato estándar del proyecto (dd/mm/yyyy)."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("Fecha vacía.")
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(raw[:10], fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Formato de fecha inválido: '{raw}'. Usa dd/mm/yyyy o YYYY-MM-DD.")


def normalize_phone(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    if not PHONE_RE.match(raw):
        raise serializers.ValidationError(
            "Ingresa un número telefónico válido (ejemplo: +503 7000 0000)."
        )
    return raw


def _coerce_field_value(definition: CustomFieldDefinition, value):
    if value is None or value == "":
        return None

    tipo = definition.tipo
    if tipo == CustomFieldDefinition.TipoDato.TEXTO:
        return str(value).strip()

    if tipo == CustomFieldDefinition.TipoDato.NUMERO:
        try:
            num = float(str(value).replace(",", ".").strip())
            return int(num) if num.is_integer() else num
        except (ValueError, TypeError):
            raise serializers.ValidationError(
                f"El campo '{definition.etiqueta}' debe ser numérico."
            ) from None

    if tipo == CustomFieldDefinition.TipoDato.FECHA:
        try:
            return parse_flexible_date(value).isoformat()
        except ValueError:
            raise serializers.ValidationError(
                f"El campo '{definition.etiqueta}' debe tener formato dd/mm/yyyy o YYYY-MM-DD."
            ) from None

    if tipo == CustomFieldDefinition.TipoDato.BOOLEANO:
        if isinstance(value, bool):
            return value
        norm = str(value).strip().lower()
        if norm in {"true", "1", "si", "sí", "yes"}:
            return True
        if norm in {"false", "0", "no"}:
            return False
        raise serializers.ValidationError(
            f"El campo '{definition.etiqueta}' debe ser verdadero/falso (Sí/No)."
        )

    if tipo == CustomFieldDefinition.TipoDato.SELECCION:
        str_val = str(value).strip()
        opciones = [str(opt) for opt in (definition.opciones or [])]
        if opciones and str_val not in opciones:
            raise serializers.ValidationError(
                f"El campo '{definition.etiqueta}' solo permite: {', '.join(opciones)}."
            )
        return str_val

    if tipo == CustomFieldDefinition.TipoDato.CORREO:
        str_val = str(value).strip().lower()
        try:
            validate_email(str_val)
        except Exception:
            raise serializers.ValidationError(
                f"El campo '{definition.etiqueta}' debe ser un correo válido."
            ) from None
        return str_val

    if tipo == CustomFieldDefinition.TipoDato.TELEFONO:
        return normalize_phone(str(value))

    if tipo == CustomFieldDefinition.TipoDato.URL:
        str_val = str(value).strip()
        try:
            URLValidator()(str_val)
        except Exception:
            raise serializers.ValidationError(
                f"El campo '{definition.etiqueta}' debe ser una URL válida."
            ) from None
        return str_val

    return value


def validate_custom_fields(
    organizacion_id: int,
    entidad: str,
    incoming: dict | None,
    *,
    existing: dict | None = None,
    partial: bool = False,
) -> dict:
    """Valida campos dinámicos contra las definiciones activas en BD."""
    if incoming is None:
        incoming = {}
    if not isinstance(incoming, dict):
        raise serializers.ValidationError("campos_dinamicos debe ser un objeto JSON clave/valor.")

    defs = list(
        CustomFieldDefinition.objects.filter(
            organizacion_id=organizacion_id,
            entidad=entidad,
            activo=True,
        )
    )
    defs_by_key = {d.clave: d for d in defs}

    unknown = [k for k in incoming.keys() if k not in defs_by_key]
    if unknown:
        raise serializers.ValidationError(
            {
                key: f"El campo dinámico '{key}' no está definido o está inactivo."
                for key in unknown
            }
        )

    merged = dict(existing or {})
    errors: dict[str, str] = {}

    for key, val in incoming.items():
        definition = defs_by_key[key]
        try:
            coerced = _coerce_field_value(definition, val)
            if coerced is None:
                merged.pop(key, None)
            else:
                merged[key] = coerced
        except serializers.ValidationError as exc:
            detail = exc.detail[0] if isinstance(exc.detail, list) else exc.detail
            errors[key] = str(detail)

    if not partial:
        for definition in defs:
            if definition.requerido and definition.clave not in merged:
                errors[definition.clave] = f"El campo '{definition.etiqueta}' es obligatorio."

    if errors:
        raise serializers.ValidationError(errors)

    return merged
