"""Encuesta CSAT automática: envío al cerrar y captura de la respuesta 1–5."""

import re
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.campaigns.models import CsatResponse, CsatSettings, CsatSurvey, TipoEncuesta
from apps.inbox.models import Conversation, Message
from apps.inbox.services import send_conversation_message

CERRADAS = (Conversation.Estado.RESUELTA, Conversation.Estado.CERRADA)
_PUNTAJE = re.compile(r"^\s*(\d{1,2})(?:\D|$)")
# Rango válido por tipo de encuesta.
RANGOS = {TipoEncuesta.CSAT: (1, 5), TipoEncuesta.NPS: (0, 10)}


def enviar_encuesta(conv: Conversation) -> CsatSurvey | None:
    """Envía la pregunta por el mismo canal (captura en dev). Una sola vez por conversación."""
    cfg = CsatSettings.objects.filter(organizacion_id=conv.organizacion_id, activa=True).first()
    if not cfg or conv.estado not in CERRADAS:
        return None
    try:
        with transaction.atomic():
            enc = CsatSurvey.objects.create(
                organizacion_id=conv.organizacion_id, conversacion=conv, tipo=cfg.tipo,
                vence_en=timezone.now() + timedelta(hours=cfg.horas_vigencia),
            )
    except IntegrityError:
        return None
    try:
        plantilla = cfg.plantilla
        send_conversation_message(
            conv,
            contenido=plantilla.nombre if plantilla else cfg.texto,
            tipo=Message.TipoMensaje.TEMPLATE if plantilla else Message.TipoMensaje.TEXT,
            es_bot=True, check_window=False,
            metadata={"csat": True, **(
                {"template_name": plantilla.nombre, "language_code": plantilla.idioma}
                if plantilla else {})},
        )
    except Exception as exc:  # noqa: BLE001 - cerrar la conversación nunca debe fallar por esto
        enc.estado, enc.error = CsatSurvey.Estado.FALLIDA, str(exc)[:300]
        enc.save(update_fields=["estado", "error"])
    return enc


def registrar_respuesta(channel, event) -> Message | None:
    """Si el mensaje entrante contesta una encuesta vigente, lo liga a esa conversación.

    Devuelve el Message guardado (en la conversación cerrada) o None si no es respuesta CSAT.
    """
    m = _PUNTAJE.match(event.content or "")
    if not m:
        return None
    enc = (
        CsatSurvey.objects.select_related("conversacion")
        .filter(
            organizacion=channel.organizacion, conversacion__canal=channel,
            conversacion__contacto_external_id=event.sender_external_id,
            estado=CsatSurvey.Estado.ENVIADA, vence_en__gte=timezone.now(),
        )
        .order_by("-id").first()
    )
    if not enc:
        return None
    puntaje = int(m.group(1))
    minimo, maximo = RANGOS[enc.tipo]
    if not minimo <= puntaje <= maximo:
        return None
    conv = enc.conversacion
    with transaction.atomic():
        msg = Message.objects.create(
            organizacion=channel.organizacion, conversacion=conv,
            direccion=Message.Direccion.ENTRANTE, contenido=event.content,
            external_message_id=event.external_message_id,
            estado_entrega=Message.EstadoEntrega.RECIBIDO, metadata={"csat": True},
        )
        CsatResponse.objects.get_or_create(
            conversacion=conv,
            defaults={"organizacion": channel.organizacion, "tipo": enc.tipo, "puntaje": puntaje,
                      "comentario": (event.content or "")[m.end(1):].strip(" .,-:")[:500]},
        )
        enc.estado = CsatSurvey.Estado.RESPONDIDA
        enc.save(update_fields=["estado"])
    return msg
