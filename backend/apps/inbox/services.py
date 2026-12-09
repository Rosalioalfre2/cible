import logging
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.channels.adapters import OutboundResult, send_outbound_message
from apps.channels.meta import NormalizedInboundEvent, NormalizedStatusEvent
from apps.channels.models import Channel
from apps.channels.observability import log_structured
from apps.channels.whatsapp_window import (
    CTWA_FREE_ENTRY_WINDOW_HOURS,
    get_whatsapp_window_status,
    validate_whatsapp_window,
)
from apps.core.models import Department, Organization, User
from apps.inbox.models import ACDRule, Conversation, InternalNote, Message, QuickReply, SLAPolicy
from apps.inbox.realtime import publish_inbox_event

logger = logging.getLogger("apps.inbox.pipeline")

_DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_MENTION_EMAIL_RE = re.compile(r"@([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
_MENTION_HANDLE_RE = re.compile(r"(?<!\w)@([A-Za-z0-9._-]{2,64})")


def get_ctwa_free_entry_until(conversation: Conversation) -> datetime | None:
    raw = (conversation.metadata or {}).get("ctwa_free_entry_until")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return None


def get_conversation_window(conversation: Conversation, now: datetime | None = None) -> dict:
    return get_whatsapp_window_status(
        conversation.canal.tipo,
        conversation.ultima_interaccion_entrante_en,
        now=now,
        ctwa_free_entry_until=get_ctwa_free_entry_until(conversation),
    )


def is_bot_paused(conversation: Conversation, now: datetime | None = None) -> bool:
    """Indica si el bot está pausado actualmente (considerando pausas temporales)."""
    if not conversation.bot_pausado:
        return False
    current = now or timezone.now()
    if conversation.bot_pausado_hasta and conversation.bot_pausado_hasta <= current:
        conversation.bot_pausado = False
        conversation.bot_pausado_hasta = None
        conversation.save(update_fields=["bot_pausado", "bot_pausado_hasta", "actualizado_en"])
        return False
    return True


def pause_bot(
    conversation: Conversation,
    *,
    user: User | None = None,
    minutos: int | None = None,
    motivo: str = "",
) -> Conversation:
    now = timezone.now()
    conversation.bot_pausado = True
    conversation.bot_pausado_por = user
    conversation.bot_pausado_motivo = motivo[:240]
    conversation.bot_pausado_hasta = (now + timedelta(minutes=minutos)) if minutos else None
    conversation.save(
        update_fields=[
            "bot_pausado",
            "bot_pausado_por",
            "bot_pausado_motivo",
            "bot_pausado_hasta",
            "actualizado_en",
        ]
    )
    publish_inbox_event(
        conversation.organizacion_id,
        "conversation.bot_paused",
        {
            "conversacion_id": conversation.id,
            "asignado_a_id": conversation.asignado_a_id,
            "departamento_id": conversation.departamento_id,
            "bot_pausado": True,
            "bot_pausado_hasta": conversation.bot_pausado_hasta.isoformat()
            if conversation.bot_pausado_hasta
            else None,
            "motivo": conversation.bot_pausado_motivo,
        },
    )
    return conversation


def resume_bot(conversation: Conversation, *, user: User | None = None) -> Conversation:
    conversation.bot_pausado = False
    conversation.bot_pausado_hasta = None
    conversation.bot_pausado_motivo = ""
    conversation.save(
        update_fields=[
            "bot_pausado",
            "bot_pausado_hasta",
            "bot_pausado_motivo",
            "actualizado_en",
        ]
    )
    publish_inbox_event(
        conversation.organizacion_id,
        "conversation.bot_resumed",
        {
            "conversacion_id": conversation.id,
            "asignado_a_id": conversation.asignado_a_id,
            "departamento_id": conversation.departamento_id,
            "bot_pausado": False,
            "reanudado_por_id": user.id if user else None,
        },
    )
    return conversation


def is_within_business_hours(channel: Channel, now: datetime | None = None) -> bool:
    """Evalúa `channel.horario_atencion` en la zona horaria configurada."""
    cfg = channel.horario_atencion or {}
    if not cfg.get("activo"):
        return True
    tz_name = cfg.get("zona_horaria") or channel.organizacion.zona_horaria or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")

    local_now = (now or timezone.now()).astimezone(tz)
    day_key = _DAY_KEYS[local_now.weekday()]
    day_cfg = (cfg.get("dias") or {}).get(day_key)
    if not day_cfg or day_cfg.get("cerrado"):
        return False

    inicio = day_cfg.get("inicio")
    fin = day_cfg.get("fin")
    if not inicio or not fin:
        return True
    try:
        h1, m1 = [int(x) for x in str(inicio).split(":")[:2]]
        h2, m2 = [int(x) for x in str(fin).split(":")[:2]]
    except ValueError:
        return True
    current_minutes = local_now.hour * 60 + local_now.minute
    return (h1 * 60 + m1) <= current_minutes <= (h2 * 60 + m2)


# ---------------------------------------------------------------------------
# SLA Engine
# ---------------------------------------------------------------------------


def resolve_sla_policy(
    organizacion: Organization,
    *,
    departamento_id: int | None = None,
    tipo_canal: str = "",
    prioridad: str = "",
) -> SLAPolicy | None:
    policies = list(SLAPolicy.objects.filter(organizacion=organizacion, activo=True))
    if not policies:
        return None

    best_policy = None
    best_score = -1
    for p in policies:
        if p.departamento_id and p.departamento_id != departamento_id:
            continue
        if p.tipo_canal and p.tipo_canal != tipo_canal:
            continue
        if p.prioridad and p.prioridad != prioridad:
            continue
        score = (
            (8 if p.departamento_id else 0)
            + (4 if p.tipo_canal else 0)
            + (2 if p.prioridad else 0)
            + (1 if p.es_default else 0)
        )
        if score > best_score:
            best_score = score
            best_policy = p
    return best_policy


def apply_sla_to_conversation(
    conversation: Conversation, *, base_time: datetime | None = None
) -> Conversation:
    policy = resolve_sla_policy(
        conversation.organizacion,
        departamento_id=conversation.departamento_id,
        tipo_canal=conversation.canal.tipo,
        prioridad=conversation.prioridad,
    )
    if not policy:
        return conversation

    start = base_time or conversation.creado_en or timezone.now()
    conversation.sla_policy = policy
    conversation.sla_primera_respuesta_vence_en = start + timedelta(
        minutes=policy.primera_respuesta_minutos
    )
    conversation.sla_resolucion_vence_en = start + timedelta(minutes=policy.resolucion_minutos)
    conversation.save(
        update_fields=[
            "sla_policy",
            "sla_primera_respuesta_vence_en",
            "sla_resolucion_vence_en",
            "actualizado_en",
        ]
    )
    log_structured(
        logger,
        logging.INFO,
        "ingest.sla_applied",
        organizacion_id=conversation.organizacion_id,
        conversacion_id=conversation.id,
        sla_policy_id=policy.id,
        primera_respuesta_vence_en=conversation.sla_primera_respuesta_vence_en.isoformat(),
    )
    return conversation


def compute_sla_status(conversation: Conversation, now: datetime | None = None) -> dict:
    current = now or timezone.now()
    policy = conversation.sla_policy
    if not policy and not conversation.sla_primera_respuesta_vence_en:
        return {
            "tiene_sla": False,
            "estado": "sin_sla",
            "incumplido": False,
            "primera_respuesta_cumplida": conversation.primera_respuesta_en is not None,
            "primera_respuesta_vence_en": None,
            "resolucion_vence_en": None,
            "segundos_restantes_primera_respuesta": None,
            "segundos_restantes_resolucion": None,
        }

    alerta_pct = (policy.alerta_porcentaje if policy else 80) / 100.0
    fr_due = conversation.sla_primera_respuesta_vence_en
    res_due = conversation.sla_resolucion_vence_en

    fr_breached = False
    fr_remaining = None
    if fr_due:
        if conversation.primera_respuesta_en:
            fr_breached = conversation.primera_respuesta_en > fr_due
            fr_remaining = 0
        else:
            fr_remaining = int((fr_due - current).total_seconds())
            fr_breached = fr_remaining < 0

    res_breached = False
    res_remaining = None
    if res_due:
        if conversation.resuelta_en or conversation.estado in (
            Conversation.Estado.RESUELTA,
            Conversation.Estado.CERRADA,
        ):
            resolved_at = conversation.resuelta_en or current
            res_breached = resolved_at > res_due
            res_remaining = 0
        else:
            res_remaining = int((res_due - current).total_seconds())
            res_breached = res_remaining < 0

    incumplido = conversation.sla_incumplido or fr_breached or res_breached
    if incumplido:
        estado = "incumplido"
    elif conversation.estado in (Conversation.Estado.RESUELTA, Conversation.Estado.CERRADA):
        estado = "cumplido"
    else:
        estado = "en_tiempo"
        if policy and fr_due and not conversation.primera_respuesta_en:
            total_s = policy.primera_respuesta_minutos * 60
            elapsed_s = (current - conversation.creado_en).total_seconds()
            if total_s > 0 and (elapsed_s / total_s) >= alerta_pct:
                estado = "en_riesgo"
        if estado == "en_tiempo" and policy and res_due:
            total_s = policy.resolucion_minutos * 60
            elapsed_s = (current - conversation.creado_en).total_seconds()
            if total_s > 0 and (elapsed_s / total_s) >= alerta_pct:
                estado = "en_riesgo"

    return {
        "tiene_sla": True,
        "estado": estado,
        "incumplido": incumplido,
        "primera_respuesta_cumplida": conversation.primera_respuesta_en is not None,
        "primera_respuesta_vence_en": fr_due.isoformat() if fr_due else None,
        "resolucion_vence_en": res_due.isoformat() if res_due else None,
        "segundos_restantes_primera_respuesta": fr_remaining,
        "segundos_restantes_resolucion": res_remaining,
    }


def marcar_sla_vencidos(now: datetime | None = None) -> int:
    """Marca conversaciones con primera respuesta vencida y avisa por SSE (una sola vez)."""
    current = now or timezone.now()
    vencidas = list(
        Conversation.objects.unscoped()
        .filter(
            sla_incumplido=False,
            primera_respuesta_en__isnull=True,
            sla_primera_respuesta_vence_en__lt=current,
            estado__in=[Conversation.Estado.ABIERTA, Conversation.Estado.PENDIENTE],
            organizacion__estado=Organization.Estado.ACTIVA,
        )
    )
    for conv in vencidas:
        conv.sla_incumplido = True
        conv.save(update_fields=["sla_incumplido", "actualizado_en"])
        publish_inbox_event(
            conv.organizacion_id,
            "conversation.sla_breached",
            {
                "conversacion_id": conv.id,
                "contacto_nombre": conv.contacto_nombre,
                "asignado_a_id": conv.asignado_a_id,
                "departamento_id": conv.departamento_id,
                "vencio_en": conv.sla_primera_respuesta_vence_en.isoformat(),
            },
        )
    return len(vencidas)


# ---------------------------------------------------------------------------
# ACD Engine (Automatic Assignment)
# ---------------------------------------------------------------------------


def _select_acd_rule(conversation: Conversation) -> ACDRule | None:
    rules = list(
        ACDRule.objects.filter(organizacion_id=conversation.organizacion_id, activo=True).order_by(
            "prioridad_orden", "id"
        )
    )
    best_rule = None
    best_score = -1
    for r in rules:
        if r.canal_id and r.canal_id != conversation.canal_id:
            continue
        if r.departamento_id and r.departamento_id != conversation.departamento_id:
            continue
        score = (4 if r.canal_id else 0) + (2 if r.departamento_id else 0)
        if score > best_score:
            best_score = score
            best_rule = r
    return best_rule


def assign_conversation_acd(conversation: Conversation, *, force: bool = False) -> User | None:
    """Ejecuta asignación automática (ACD) según las reglas configuradas en BD."""
    if conversation.asignado_a_id and not force:
        return conversation.asignado_a

    rule = _select_acd_rule(conversation)
    if not rule or rule.estrategia == ACDRule.Estrategia.MANUAL:
        return None

    agents_qs = User.objects.filter(
        organizacion_id=conversation.organizacion_id,
        is_active=True,
    )
    if rule.solo_en_servicio:
        agents_qs = agents_qs.filter(en_servicio=True)
    if conversation.departamento_id:
        agents_qs = agents_qs.filter(departamentos__id=conversation.departamento_id)

    # Filtrar solo usuarios con permiso de responder conversaciones (o superusuarios)
    agents_qs = (
        agents_qs.filter(
            Q(is_superuser=True) | Q(rol__permisos__codigo="inbox:conversacion:responder")
        )
        .distinct()
        .annotate(
            carga_activa=Count(
                "conversaciones_asignadas",
                filter=Q(
                    conversaciones_asignadas__estado__in=[
                        Conversation.Estado.ABIERTA,
                        Conversation.Estado.PENDIENTE,
                    ]
                ),
            )
        )
        .order_by("id")
    )

    candidates = [
        ag for ag in agents_qs if ag.carga_activa < rule.max_conversaciones_por_asesor
    ]
    if not candidates:
        return None

    chosen: User
    if rule.estrategia == ACDRule.Estrategia.ROUND_ROBIN:
        last_id = rule.ultimo_asesor_asignado_id or 0
        next_candidates = [ag for ag in candidates if ag.id > last_id]
        chosen = next_candidates[0] if next_candidates else candidates[0]
        rule.ultimo_asesor_asignado_id = chosen.id
        rule.save(update_fields=["ultimo_asesor_asignado_id", "actualizado_en"])
    else:
        # Menor carga activa (desempate por ID)
        chosen = min(candidates, key=lambda ag: (ag.carga_activa, ag.id))

    conversation.asignado_a = chosen
    conversation.save(update_fields=["asignado_a", "actualizado_en"])

    Message.objects.create(
        organizacion=conversation.organizacion,
        conversacion=conversation,
        direccion=Message.Direccion.SISTEMA,
        tipo=Message.TipoMensaje.SYSTEM,
        contenido=f"Conversación asignada automáticamente a {chosen.nombre_completo or chosen.email} ({rule.get_estrategia_display()}).",
        estado_entrega=Message.EstadoEntrega.RECIBIDO,
        metadata={"acd_rule_id": rule.id, "estrategia": rule.estrategia, "asesor_id": chosen.id},
    )

    log_structured(
        logger,
        logging.INFO,
        "ingest.acd_assigned",
        organizacion_id=conversation.organizacion_id,
        conversacion_id=conversation.id,
        asignado_a_id=chosen.id,
        estrategia=rule.estrategia,
    )
    publish_inbox_event(
        conversation.organizacion_id,
        "conversation.assigned",
        {
            "conversacion_id": conversation.id,
            "asignado_a_id": chosen.id,
            "asignado_a_nombre": chosen.nombre_completo or chosen.email,
            "departamento_id": conversation.departamento_id,
            "automatico": True,
        },
    )
    return chosen


# ---------------------------------------------------------------------------
# Notas internas con @menciones y Respuestas rápidas
# ---------------------------------------------------------------------------


def extract_mentioned_users(
    organizacion: Organization, content: str, explicit_ids: list[int] | None = None
) -> list[User]:
    """Resuelve usuarios mencionados por `@email`, `@prefijo` o `menciones_ids` en la organización."""
    matched_ids: set[int] = set(explicit_ids or [])
    emails = {m.lower() for m in _MENTION_EMAIL_RE.findall(content or "")}
    handles = {m.lower() for m in _MENTION_HANDLE_RE.findall(content or "")}

    org_users = User.objects.filter(organizacion=organizacion, is_active=True)
    if emails:
        for uid in org_users.filter(email__in=emails).values_list("id", flat=True):
            matched_ids.add(uid)
    if handles:
        for u in org_users.only("id", "email", "username"):
            local_part = u.email.split("@")[0].lower()
            if u.username.lower() in handles or local_part in handles:
                matched_ids.add(u.id)

    if not matched_ids:
        return []
    return list(org_users.filter(id__in=matched_ids))


def create_internal_note(
    conversation: Conversation,
    *,
    autor: User,
    contenido: str,
    menciones_ids: list[int] | None = None,
) -> InternalNote:
    mentioned = extract_mentioned_users(conversation.organizacion, contenido, menciones_ids)
    note = InternalNote.objects.create(
        organizacion=conversation.organizacion,
        conversacion=conversation,
        autor=autor,
        contenido=contenido,
    )
    if mentioned:
        note.menciones.set(mentioned)

    mentioned_ids = [u.id for u in mentioned]
    publish_inbox_event(
        conversation.organizacion_id,
        "note.created",
        {
            "conversacion_id": conversation.id,
            "nota_id": note.id,
            "autor_id": autor.id,
            "autor_nombre": autor.nombre_completo or autor.email,
            "asignado_a_id": conversation.asignado_a_id,
            "departamento_id": conversation.departamento_id,
            "mencionados_ids": mentioned_ids,
            "contenido": contenido[:200],
        },
    )
    return note


def render_quick_reply(
    quick_reply: QuickReply,
    *,
    conversation: Conversation | None = None,
    user: User | None = None,
) -> str:
    text = quick_reply.contenido
    replacements = {
        "{{organizacion}}": quick_reply.organizacion.nombre,
        "{{asesor_nombre}}": (user.nombre_completo or user.email) if user else "",
        "{{contacto_nombre}}": (
            (conversation.contacto_nombre or conversation.contacto_external_id)
            if conversation
            else ""
        ),
    }
    for token, value in replacements.items():
        text = text.replace(token, value)
    return text


# ---------------------------------------------------------------------------
# Pipeline principal: Ingesta (Webhook -> Message -> NOTIFY) y Envío saliente
# ---------------------------------------------------------------------------


def ingest_inbound_message(
    channel: Channel,
    event: NormalizedInboundEvent,
) -> Message | None:
    """Ingesta idempotente: si dos reintentos del proveedor compiten, la restricción única
    `uniq_msg_entrante_canal_extid` revierte al perdedor y se devuelve el mensaje ya guardado."""
    try:
        with transaction.atomic():
            return _ingest_inbound_message(channel, event)
    except IntegrityError:
        existing = _mensaje_entrante_existente(channel, event)
        if existing is None:
            raise
        return existing


def _mensaje_entrante_existente(channel: Channel, event: NormalizedInboundEvent) -> Message | None:
    if not event.external_message_id:
        return None
    return Message.objects.filter(
        organizacion=channel.organizacion,
        canal=channel,
        direccion=Message.Direccion.ENTRANTE,
        external_message_id=event.external_message_id,
    ).first()


def _ingest_inbound_message(
    channel: Channel,
    event: NormalizedInboundEvent,
) -> Message | None:
    """Ingesta un evento entrante normalizado en el Inbox.

    Flujo completo:
    1) Deduplicación por `external_message_id`.
    2) Localización o creación de `Conversation` abierta/pendiente.
    3) Creación de `Message` entrante y actualización de ventana 24h + no_leidos.
    4) Aplicación de política SLA (si nueva conversación) y ACD (si sin asignar).
    5) Respuesta automática de bienvenida / fuera de horario (si el bot no está pausado).
    6) Publicación de evento en tiempo real vía PostgreSQL `NOTIFY`.
    """
    now = event.timestamp or timezone.now()

    if event.external_message_id:
        existing = Message.objects.filter(
            organizacion=channel.organizacion,
            external_message_id=event.external_message_id,
        ).first()
        if existing:
            log_structured(
                logger,
                logging.INFO,
                "ingest.deduplicated",
                organizacion_id=channel.organizacion_id,
                canal_id=channel.id,
                external_message_id=event.external_message_id,
                mensaje_id=existing.id,
            )
            return existing

    # Respuesta 1–5 a una encuesta CSAT: se liga a la conversación cerrada, no abre otra.
    from apps.campaigns.csat import registrar_respuesta

    if csat_msg := registrar_respuesta(channel, event):
        return csat_msg

    conversation = (
        Conversation.objects.select_for_update()
        .filter(
            organizacion=channel.organizacion,
            canal=channel,
            contacto_external_id=event.sender_external_id,
            estado__in=[Conversation.Estado.ABIERTA, Conversation.Estado.PENDIENTE],
        )
        .order_by("-id")
        .first()
    )

    is_new = conversation is None
    if is_new:
        conversation = Conversation.objects.create(
            organizacion=channel.organizacion,
            canal=channel,
            departamento=channel.departamento_default,
            contacto_external_id=event.sender_external_id,
            contacto_nombre=event.sender_name or event.sender_external_id,
            contacto_telefono=event.sender_phone,
            estado=Conversation.Estado.ABIERTA,
            metadata={},
        )
    else:
        updated_fields: list[str] = []
        if event.sender_name and conversation.contacto_nombre in ("", conversation.contacto_external_id):
            conversation.contacto_nombre = event.sender_name
            updated_fields.append("contacto_nombre")
        if event.sender_phone and not conversation.contacto_telefono:
            conversation.contacto_telefono = event.sender_phone
            updated_fields.append("contacto_telefono")
        if updated_fields:
            conversation.save(update_fields=updated_fields)

    # Registrar atribución Click-to-WhatsApp (CTWA) -> ventana extendida 72h
    if (event.metadata or {}).get("ctwa_referral"):
        meta = dict(conversation.metadata or {})
        meta["ctwa_referral"] = event.metadata["ctwa_referral"]
        meta["ctwa_free_entry_until"] = (
            now + timedelta(hours=CTWA_FREE_ENTRY_WINDOW_HOURS)
        ).isoformat()
        conversation.metadata = meta

    msg_tipo = (
        event.message_type
        if event.message_type in Message.TipoMensaje.values
        else Message.TipoMensaje.TEXT
    )
    message = Message.objects.create(
        organizacion=channel.organizacion,
        conversacion=conversation,
        direccion=Message.Direccion.ENTRANTE,
        tipo=msg_tipo,
        contenido=event.content,
        media_url=event.media_url,
        media_mime=event.media_mime,
        external_message_id=event.external_message_id,
        estado_entrega=Message.EstadoEntrega.RECIBIDO,
        metadata=event.metadata or {},
    )

    conversation.no_leidos += 1
    conversation.ultimo_mensaje_texto = (event.content or f"[{msg_tipo}]")[:300]
    conversation.ultimo_mensaje_en = now
    conversation.ultima_interaccion_entrante_en = now
    conversation.save(
        update_fields=[
            "no_leidos",
            "ultimo_mensaje_texto",
            "ultimo_mensaje_en",
            "ultima_interaccion_entrante_en",
            "metadata",
            "actualizado_en",
        ]
    )

    log_structured(
        logger,
        logging.INFO,
        "ingest.message_created",
        organizacion_id=channel.organizacion_id,
        canal_id=channel.id,
        canal_tipo=channel.tipo,
        conversacion_id=conversation.id,
        mensaje_id=message.id,
        is_new_conversation=is_new,
    )

    if is_new:
        apply_sla_to_conversation(conversation, base_time=now)

    if not conversation.asignado_a_id:
        assign_conversation_acd(conversation)

    # Flujos del constructor: si uno toma el mensaje, no se envía la respuesta automática base.
    flow_run = None
    if not is_bot_paused(conversation, now=now):
        if msg_tipo == Message.TipoMensaje.TEXT:
            flow_run = _procesar_flujos(channel, conversation, event.content, now)
        if flow_run is None:
            _maybe_send_auto_replies(channel, conversation, now=now)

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
            "asignado_a_id": conversation.asignado_a_id,
            "departamento_id": conversation.departamento_id,
            "no_leidos": conversation.no_leidos,
            "es_nueva_conversacion": is_new,
        },
    )
    return message


def _procesar_flujos(channel: Channel, conversation: Conversation, texto: str, now: datetime):
    """Entrega el texto entrante al motor de flujos; un fallo se registra y no rompe la ingesta."""
    try:
        from apps.flows.engine import procesar_evento

        with transaction.atomic():  # savepoint: un error de BD no invalida la ingesta
            run = procesar_evento(
                channel.organizacion,
                {"tipo": "mensaje", "texto": texto, "en": now},
                contacto_id=conversation.contacto_id_ref,
                conversacion_id=conversation.id,
            )
    except Exception:  # noqa: BLE001
        logger.exception("flows.procesar_evento falló (conversacion_id=%s)", conversation.id)
        return None
    if run:
        conversation.refresh_from_db()  # el flujo pudo derivar/asignar
    return run


def enviar_mensaje_flujo(
    conversacion_id: int,
    texto: str,
    opciones: list[dict] | None = None,
    *,
    organizacion_id: int | None = None,
):
    """Mensaje del bot desde un flujo. Valida organización y estado activo."""
    qs = Conversation.objects.select_related("canal", "organizacion").filter(pk=conversacion_id)
    if organizacion_id is not None:
        qs = qs.filter(organizacion_id=organizacion_id)
    conversation = qs.get()
    if not conversation.organizacion.activo:
        return None
    if opciones:
        lista = "\n".join(f"{i}. {o['titulo']}" for i, o in enumerate(opciones, 1))
        texto = f"{texto}\n\n{lista}" if texto else lista
    return send_conversation_message(
        conversation, contenido=texto, tipo=Message.TipoMensaje.TEXT, es_bot=True, check_window=False
    )


def derivar_conversacion(
    conversacion_id: int,
    area_id: int,
    mensaje: str = "",
    *,
    organizacion_id: int | None = None,
) -> Conversation:
    """Asigna el área a la conversación, aplica ACD y deja el mensaje como nota interna."""
    qs = Conversation.objects.select_related("canal", "organizacion").filter(pk=conversacion_id)
    if organizacion_id is not None:
        qs = qs.filter(organizacion_id=organizacion_id)
    conversation = qs.get()
    if not conversation.organizacion.activo:
        return conversation
    area = Department.objects.get(pk=area_id, organizacion_id=conversation.organizacion_id)
    conversation.departamento = area
    conversation.asignado_a = None
    conversation.save(update_fields=["departamento", "asignado_a", "actualizado_en"])
    assign_conversation_acd(conversation, force=True)
    note = InternalNote.objects.create(
        organizacion=conversation.organizacion,
        conversacion=conversation,
        autor=None,
        contenido=f"Derivado por flujo al área {area.nombre}." + (f" {mensaje}" if mensaje else ""),
    )
    publish_inbox_event(
        conversation.organizacion_id,
        "conversation.assigned",
        {
            "conversacion_id": conversation.id,
            "asignado_a_id": conversation.asignado_a_id,
            "departamento_id": area.id,
            "automatico": True,
            "nota_id": note.id,
        },
    )
    return conversation


def _maybe_send_auto_replies(
    channel: Channel, conversation: Conversation, *, now: datetime
) -> None:
    if channel.mensaje_bienvenida and not conversation.bienvenida_enviada_en:
        send_conversation_message(
            conversation,
            contenido=channel.mensaje_bienvenida,
            tipo=Message.TipoMensaje.TEXT,
            es_bot=True,
            check_window=False,
        )
        conversation.bienvenida_enviada_en = now
        conversation.save(update_fields=["bienvenida_enviada_en", "actualizado_en"])

    if channel.mensaje_fuera_horario and not is_within_business_hours(channel, now=now):
        last_sent = conversation.fuera_horario_enviado_en
        if not last_sent or (now - last_sent) >= timedelta(hours=12):
            send_conversation_message(
                conversation,
                contenido=channel.mensaje_fuera_horario,
                tipo=Message.TipoMensaje.TEXT,
                es_bot=True,
                check_window=False,
            )
            conversation.fuera_horario_enviado_en = now
            conversation.save(update_fields=["fuera_horario_enviado_en", "actualizado_en"])


def process_delivery_status(channel: Channel, status_event: NormalizedStatusEvent) -> bool:
    """Actualiza el estado de entrega de un mensaje saliente y notifica por SSE."""
    msg = Message.objects.filter(
        organizacion=channel.organizacion,
        external_message_id=status_event.external_message_id,
    ).select_related("conversacion").first()
    if not msg:
        # Puede ser un envío de campaña (no vive en una conversación).
        from apps.campaigns.services import registrar_estado_entrega

        return registrar_estado_entrega(
            channel.organizacion, status_event.external_message_id, status_event.status
        )

    msg.estado_entrega = status_event.status
    if status_event.error_detail:
        msg.error_detalle = status_event.error_detail
    msg.save(update_fields=["estado_entrega", "error_detalle"])

    publish_inbox_event(
        channel.organizacion_id,
        "message.status",
        {
            "conversacion_id": msg.conversacion_id,
            "mensaje_id": msg.id,
            "external_message_id": msg.external_message_id,
            "estado_entrega": msg.estado_entrega,
            "asignado_a_id": msg.conversacion.asignado_a_id,
            "departamento_id": msg.conversacion.departamento_id,
        },
    )
    return True


def send_conversation_message(
    conversation: Conversation,
    *,
    contenido: str = "",
    tipo: str = Message.TipoMensaje.TEXT,
    autor_usuario: User | None = None,
    es_bot: bool = False,
    archivo=None,
    media_url: str = "",
    media_mime: str = "",
    metadata: dict | None = None,
    check_window: bool = True,
    http_client=None,
) -> tuple[Message, OutboundResult]:
    """Envía un mensaje saliente en una conversación respetando ventana 24h y OUTBOUND_MODE."""
    now = timezone.now()

    if check_window:
        validate_whatsapp_window(
            conversation.canal,
            conversation.ultima_interaccion_entrante_en,
            tipo,
            now=now,
            ctwa_free_entry_until=get_ctwa_free_entry_until(conversation),
        )

    message = Message.objects.create(
        organizacion=conversation.organizacion,
        conversacion=conversation,
        direccion=Message.Direccion.SALIENTE,
        tipo=tipo,
        contenido=contenido,
        archivo=archivo,
        media_url=media_url,
        media_mime=media_mime or (getattr(archivo, "content_type", "") if archivo else ""),
        autor_usuario=autor_usuario,
        es_bot=es_bot,
        estado_entrega=Message.EstadoEntrega.PENDIENTE,
        metadata=metadata or {},
    )

    effective_media_url = media_url
    if not effective_media_url and message.archivo:
        effective_media_url = message.archivo.url

    result = send_outbound_message(
        channel=conversation.canal,
        recipient=conversation.contacto_external_id,
        message_type=tipo,
        content=contenido,
        media_url=effective_media_url,
        metadata=metadata,
        conversacion_id=conversation.id,
        mensaje_id=message.id,
        http_client=http_client,
    )

    msg_meta = dict(message.metadata or {})
    if result.capture_id:
        msg_meta["capture_id"] = result.capture_id

    if result.success:
        message.external_message_id = result.external_message_id
        message.estado_entrega = (
            Message.EstadoEntrega.CAPTURADO if result.captured else Message.EstadoEntrega.ENVIADO
        )
    else:
        message.estado_entrega = Message.EstadoEntrega.FALLIDO
        message.error_detalle = result.error

    message.metadata = msg_meta
    message.save(update_fields=["external_message_id", "estado_entrega", "error_detalle", "metadata"])

    # Actualizar conversación y SLA de primera respuesta humana
    conv_fields = ["ultimo_mensaje_texto", "ultimo_mensaje_en", "actualizado_en"]
    conversation.ultimo_mensaje_texto = (contenido or f"[{tipo}]")[:300]
    conversation.ultimo_mensaje_en = now

    if not es_bot:
        conversation.no_leidos = 0
        conv_fields.append("no_leidos")
        if conversation.primera_respuesta_en is None:
            conversation.primera_respuesta_en = now
            conv_fields.append("primera_respuesta_en")
            if (
                conversation.sla_primera_respuesta_vence_en
                and now > conversation.sla_primera_respuesta_vence_en
            ):
                conversation.sla_incumplido = True
                conv_fields.append("sla_incumplido")

    conversation.save(update_fields=conv_fields)

    log_structured(
        logger,
        logging.INFO,
        "outbound.captured" if result.captured else ("outbound.sent" if result.success else "outbound.failed"),
        organizacion_id=conversation.organizacion_id,
        conversacion_id=conversation.id,
        mensaje_id=message.id,
        canal_tipo=conversation.canal.tipo,
        captured=result.captured,
        capture_id=result.capture_id,
        success=result.success,
    )

    publish_inbox_event(
        conversation.organizacion_id,
        "message.created",
        {
            "conversacion_id": conversation.id,
            "mensaje_id": message.id,
            "canal_id": conversation.canal_id,
            "canal_tipo": conversation.canal.tipo,
            "direccion": message.direccion,
            "tipo": message.tipo,
            "contenido": message.contenido[:200],
            "estado_entrega": message.estado_entrega,
            "es_bot": es_bot,
            "asignado_a_id": conversation.asignado_a_id,
            "departamento_id": conversation.departamento_id,
        },
    )
    return message, result
