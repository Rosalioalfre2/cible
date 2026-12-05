from datetime import timedelta

from django.db import transaction
from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q
from django.utils import timezone

from apps.campaigns.client import listar_plantillas_meta
from apps.campaigns.models import (
    Campaign,
    CampaignRecipient,
    CampaignSettings,
    SequenceEnrollment,
    Template,
)
from apps.channels.adapters import send_outbound_message
from apps.contacts.models import Contact
from apps.core.models import Organization
from apps.core.tenancy import org_context
from apps.inbox.models import Conversation


# ---------- Plantillas ----------
def sincronizar_plantillas(channel, http_client=None) -> dict:
    """Upsert idempotente de plantillas Meta del canal."""
    creadas = actualizadas = 0
    for t in listar_plantillas_meta(channel, http_client):
        cuerpo = next(
            (c.get("text", "") for c in t.get("components", []) if c.get("type") == "BODY"), ""
        )
        _, nueva = Template.objects.update_or_create(
            canal=channel,
            nombre=t["name"],
            idioma=t.get("language", "es"),
            defaults={
                "organizacion": channel.organizacion,
                "categoria": t.get("category", ""),
                "estado": t.get("status", ""),
                "cuerpo": cuerpo,
                "componentes": t.get("components", []),
                "meta_id": str(t.get("id", "")),
                "sincronizada_en": timezone.now(),
            },
        )
        creadas += nueva
        actualizadas += not nueva
    return {"creadas": creadas, "actualizadas": actualizadas}


# ---------- Envío común ----------
def _destinatario(contacto: Contact) -> str:
    return "".join(ch for ch in (contacto.whatsapp_id or contacto.telefono) if ch.isdigit())


def _enviar(canal, contacto, plantilla, mensaje) -> tuple[bool, str]:
    """Envía un mensaje; devuelve (ok, error). Nunca lanza."""
    try:
        if plantilla:
            res = send_outbound_message(
                channel=canal,
                recipient=_destinatario(contacto),
                message_type="template",
                content=plantilla.nombre,
                metadata={"template_name": plantilla.nombre, "language_code": plantilla.idioma},
            )
        else:
            res = send_outbound_message(
                channel=canal,
                recipient=_destinatario(contacto),
                message_type="text",
                content=mensaje,
            )
        return res.success, res.error
    except Exception as exc:  # noqa: BLE001 - un fallo no debe tumbar el lote
        return False, str(exc)[:300]


def _bloqueo(contacto: Contact) -> str:
    """Motivo por el que NO se puede escribir al contacto (Habeas Data), o ''."""
    if contacto.habeas_data_estado == Contact.HabeasDataEstado.OPT_OUT:
        return "opt_out"
    if not contacto.activo:
        return "inactivo"
    if not _destinatario(contacto):
        return "sin_destinatario"
    return ""


def config_org(org) -> CampaignSettings:
    return CampaignSettings.objects.get_or_create(organizacion=org)[0]


# ---------- Campañas ----------
def preparar_campana(campana: Campaign) -> int:
    """Materializa destinatarios (idempotente). Opt-out/sin teléfono quedan como omitidos."""
    qs = Contact.objects.filter(organizacion=campana.organizacion, activo=True)
    etiquetas = list(campana.etiquetas.values_list("id", flat=True))
    if etiquetas:
        qs = qs.filter(etiquetas__in=etiquetas).distinct()
    nuevos = []
    for c in qs:
        motivo = _bloqueo(c)
        nuevos.append(
            CampaignRecipient(
                campana=campana,
                contacto=c,
                estado=CampaignRecipient.Estado.OMITIDO if motivo else CampaignRecipient.Estado.PENDIENTE,
                error=motivo,
            )
        )
    CampaignRecipient.objects.bulk_create(nuevos, ignore_conflicts=True)
    return len(nuevos)


def iniciar_campana(campana: Campaign) -> None:
    preparar_campana(campana)
    campana.estado = Campaign.Estado.EN_CURSO
    campana.iniciada_en = campana.iniciada_en or timezone.now()
    campana.save(update_fields=["estado", "iniciada_en"])


def procesar_lote(campana_id: int) -> bool:
    """Envía hasta `mensajes_por_minuto` destinatarios. True si quedan pendientes."""
    campana = (
        Campaign.objects.unscoped()
        .select_related("canal", "plantilla", "organizacion")
        .get(pk=campana_id)
    )
    if campana.estado != Campaign.Estado.EN_CURSO or not campana.organizacion.activo:
        return False
    with org_context(campana.organizacion):
        cfg = config_org(campana.organizacion)
        ahora = timezone.now()
        with transaction.atomic():
            lote = list(
                CampaignRecipient.objects.select_for_update(skip_locked=True)
                .select_related("contacto")
                .filter(campana=campana, estado=CampaignRecipient.Estado.PENDIENTE)
                .filter(Q(proximo_intento_en__isnull=True) | Q(proximo_intento_en__lte=ahora))[
                    : cfg.mensajes_por_minuto
                ]
            )
            for d in lote:
                motivo = _bloqueo(d.contacto)  # revalida: pudo hacer opt-out tras preparar
                if motivo:
                    d.estado, d.error = CampaignRecipient.Estado.OMITIDO, motivo
                else:
                    ok, err = _enviar(campana.canal, d.contacto, campana.plantilla, campana.mensaje)
                    d.intentos += 1
                    if ok:
                        d.estado, d.enviado_en, d.error = CampaignRecipient.Estado.ENVIADO, timezone.now(), ""
                    elif d.intentos >= cfg.max_reintentos:
                        d.estado, d.error = CampaignRecipient.Estado.FALLIDO, err
                    else:
                        d.error = err
                        d.proximo_intento_en = timezone.now() + timedelta(minutes=cfg.reintento_minutos)
                d.save()
        quedan = CampaignRecipient.objects.filter(
            campana=campana, estado=CampaignRecipient.Estado.PENDIENTE
        ).exists()
        if not quedan:
            campana.estado = Campaign.Estado.COMPLETADA
            campana.finalizada_en = timezone.now()
            campana.save(update_fields=["estado", "finalizada_en"])
        return quedan


def resumen_campana(campana: Campaign) -> dict:
    agg = campana.destinatarios.aggregate(
        total=Count("id"),
        pendientes=Count("id", filter=Q(estado="pendiente")),
        enviados=Count("id", filter=Q(estado="enviado")),
        fallidos=Count("id", filter=Q(estado="fallido")),
        omitidos=Count("id", filter=Q(estado="omitido")),
    )
    return agg


# ---------- Secuencias (Drip) ----------
def inscribir(secuencia, contacto) -> SequenceEnrollment:
    primer = secuencia.pasos.first()
    espera = timedelta(hours=primer.espera_horas) if primer else timedelta()
    return SequenceEnrollment.objects.get_or_create(
        secuencia=secuencia,
        contacto=contacto,
        defaults={"proximo_envio_en": timezone.now() + espera},
    )[0]


def procesar_secuencias() -> int:
    """Envía los pasos vencidos y agenda el siguiente. Devuelve cuántos envió."""
    enviados = 0
    ahora = timezone.now()
    vencidas = (
        SequenceEnrollment.objects.unscoped()
        .select_related("secuencia__canal", "secuencia__organizacion", "contacto")
        .filter(
            estado=SequenceEnrollment.Estado.ACTIVA,
            proximo_envio_en__lte=ahora,
            secuencia__activa=True,
            secuencia__organizacion__estado=Organization.Estado.ACTIVA,
        )
    )
    for ins in vencidas:
        with org_context(ins.secuencia.organizacion):
            if _bloqueo(ins.contacto):
                ins.estado = SequenceEnrollment.Estado.DETENIDA
                ins.save(update_fields=["estado"])
                continue
            pasos = list(ins.secuencia.pasos.select_related("plantilla"))
            if ins.paso_actual >= len(pasos):
                ins.estado = SequenceEnrollment.Estado.COMPLETADA
                ins.save(update_fields=["estado"])
                continue
            paso = pasos[ins.paso_actual]
            ok, _ = _enviar(ins.secuencia.canal, ins.contacto, paso.plantilla, paso.mensaje)
            if not ok:  # reintenta en el siguiente ciclo
                continue
            enviados += 1
            ins.paso_actual += 1
            if ins.paso_actual >= len(pasos):
                ins.estado = SequenceEnrollment.Estado.COMPLETADA
            else:
                ins.proximo_envio_en = ahora + timedelta(hours=pasos[ins.paso_actual].espera_horas)
            ins.save()
    return enviados


# ---------- Reportes (agregados sobre inbox) ----------
def _convs(org, desde, hasta):
    qs = Conversation.objects.filter(organizacion=org)
    if desde:
        qs = qs.filter(creado_en__date__gte=desde)
    if hasta:
        qs = qs.filter(creado_en__date__lte=hasta)
    return qs


def _seg(td):
    return round(td.total_seconds(), 1) if td else None


def reporte_sla(org, desde=None, hasta=None) -> dict:
    qs = _convs(org, desde, hasta)
    agg = qs.aggregate(total=Count("id"), incumplidas=Count("id", filter=Q(sla_incumplido=True)))
    total = agg["total"]
    agg["cumplimiento_pct"] = round(100 * (total - agg["incumplidas"]) / total, 1) if total else None
    agg["por_departamento"] = list(
        qs.values(nombre_departamento=F("departamento__nombre"))
        .annotate(total=Count("id"), incumplidas=Count("id", filter=Q(sla_incumplido=True)))
        .order_by("nombre_departamento")
    )
    return agg


def reporte_tiempos_respuesta(org, desde=None, hasta=None) -> dict:
    espera = ExpressionWrapper(F("primera_respuesta_en") - F("creado_en"), output_field=DurationField())
    qs = _convs(org, desde, hasta).filter(primera_respuesta_en__isnull=False).annotate(espera=espera)
    return {
        "respondidas": qs.count(),
        "primera_respuesta_promedio_seg": _seg(qs.aggregate(a=Avg("espera"))["a"]),
        "por_asesor": [
            {
                "asesor": r["asesor"],
                "conversaciones": r["n"],
                "primera_respuesta_promedio_seg": _seg(r["prom"]),
            }
            for r in qs.values(asesor=F("asignado_a__nombre_completo"))
            .annotate(n=Count("id"), prom=Avg("espera"))
            .order_by("asesor")
        ],
    }


def reporte_csat(org, desde=None, hasta=None) -> dict:
    from apps.campaigns.models import CsatResponse

    qs = CsatResponse.objects.filter(organizacion=org)
    if desde:
        qs = qs.filter(creado_en__date__gte=desde)
    if hasta:
        qs = qs.filter(creado_en__date__lte=hasta)
    prom = qs.aggregate(p=Avg("puntaje"))["p"]
    dist = {str(i): 0 for i in range(1, 6)}
    for r in qs.values("puntaje").annotate(n=Count("id")):
        dist[str(r["puntaje"])] = r["n"]
    return {
        "respuestas": qs.count(),
        "promedio": round(prom, 2) if prom is not None else None,
        "distribucion": dist,
    }


def lanzar_programadas() -> int:
    """Inicia campañas programadas cuya hora ya llegó (solo organizaciones activas)."""
    n = 0
    for c in (
        Campaign.objects.unscoped()
        .select_related("organizacion")
        .filter(
            estado=Campaign.Estado.PROGRAMADA,
            programada_en__lte=timezone.now(),
            organizacion__estado=Organization.Estado.ACTIVA,
        )
    ):
        with org_context(c.organizacion):
            iniciar_campana(c)
            encolar_lote(c.id)
            n += 1
    return n


def encolar_lote(campana_id: int) -> None:
    """Producción: encola en Procrastinate. Con FLOWS_SYNC (dev/tests) procesa un lote en línea."""
    from django.conf import settings

    from apps.campaigns.tasks import procesar_lote_task

    if getattr(settings, "FLOWS_SYNC", False):
        procesar_lote(campana_id)
    else:
        procesar_lote_task.defer(campana_id=campana_id)
