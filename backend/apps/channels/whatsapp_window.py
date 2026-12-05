from datetime import datetime, timedelta

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.channels.models import Channel

WHATSAPP_WINDOW_HOURS = 24
CTWA_FREE_ENTRY_WINDOW_HOURS = 72


class WhatsAppWindowExpiredError(ValidationError):
    """Error lanzado cuando se intenta enviar mensaje libre fuera de la ventana de 24h de WhatsApp."""

    def __init__(self, detail: str | None = None):
        msg = detail or (
            "La ventana de 24 horas de WhatsApp Cloud API ha expirado. "
            "Para reiniciar la conversación debes enviar una plantilla aprobada por Meta."
        )
        super().__init__({"ventana_24h": [msg]})


def get_whatsapp_window_status(
    channel_tipo: str,
    last_inbound_at: datetime | None,
    *,
    now: datetime | None = None,
    ctwa_free_entry_until: datetime | None = None,
) -> dict:
    """Calcula el estado de la ventana de atención de 24h de WhatsApp Cloud API."""
    current = now or timezone.now()
    aplica = channel_tipo == Channel.TipoCanal.WHATSAPP_CLOUD
    if not aplica:
        return {
            "aplica_ventana": False,
            "abierta": True,
            "expira_en": None,
            "segundos_restantes": 0,
            "requiere_plantilla": False,
        }

    expira_en = None
    if last_inbound_at is not None:
        expira_en = last_inbound_at + timedelta(hours=WHATSAPP_WINDOW_HOURS)

    if ctwa_free_entry_until is not None:
        if expira_en is None or ctwa_free_entry_until > expira_en:
            expira_en = ctwa_free_entry_until

    if expira_en is None:
        return {
            "aplica_ventana": True,
            "abierta": False,
            "expira_en": None,
            "segundos_restantes": 0,
            "requiere_plantilla": True,
        }

    remaining = int((expira_en - current).total_seconds())
    abierta = remaining > 0
    return {
        "aplica_ventana": True,
        "abierta": abierta,
        "expira_en": expira_en.isoformat(),
        "segundos_restantes": max(0, remaining),
        "requiere_plantilla": not abierta,
    }


def validate_whatsapp_window(
    channel: Channel,
    last_inbound_at: datetime | None,
    message_type: str,
    *,
    now: datetime | None = None,
    ctwa_free_entry_until: datetime | None = None,
) -> dict:
    """Valida si un mensaje saliente cumple con la ventana 24h de WhatsApp Cloud API."""
    status_info = get_whatsapp_window_status(
        channel.tipo,
        last_inbound_at,
        now=now,
        ctwa_free_entry_until=ctwa_free_entry_until,
    )
    if status_info["aplica_ventana"] and not status_info["abierta"] and message_type != "template":
        raise WhatsAppWindowExpiredError()
    return status_info
