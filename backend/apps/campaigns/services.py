import zlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import transaction
from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Max, Q, Sum
from django.db.models.functions import TruncMonth, TruncWeek
from django.utils import timezone

from apps.campaigns.client import listar_plantillas_meta
from apps.campaigns.models import (
    Campaign,
    CampaignRecipient,
    CampaignSettings,
    SequenceEnrollment,
    Template,
    TipoEncuesta,
    ZonaHorariaRegla,
)
from apps.channels.adapters import send_outbound_message
from apps.contacts.models import Contact
from apps.core.models import Organization
from apps.core.tenancy import org_context
from apps.inbox.models import Conversation, Message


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
def _destinatario_de(whatsapp_id: str, telefono: str) -> str:
    return "".join(ch for ch in (whatsapp_id or telefono) if ch.isdigit())


def _destinatario(contacto: Contact) -> str:
    return _destinatario_de(contacto.whatsapp_id, contacto.telefono)


def _enviar(canal, contacto, plantilla, mensaje) -> tuple[bool, str, str]:
    """Envía un mensaje; devuelve (ok, error, external_message_id). Nunca lanza."""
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
        return res.success, res.error, res.external_message_id or ""
    except Exception as exc:  # noqa: BLE001 - un fallo no debe tumbar el lote
        return False, str(exc)[:300], ""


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
def audiencia(org, incluir_ids=(), excluir_ids=()):
    """Contactos activos de la organización con alguna etiqueta `incluir` (o todos) y ninguna `excluir`."""
    qs = Contact.objects.filter(organizacion=org, activo=True)
    if incluir_ids:
        qs = qs.filter(etiquetas__in=incluir_ids)
    if excluir_ids:
        qs = qs.exclude(pk__in=Contact.objects.filter(etiquetas__in=excluir_ids).values("pk"))
    return qs.distinct()


def conteo_audiencia(org, incluir_ids=(), excluir_ids=()) -> dict:
    """Conteo previo: total de la audiencia y cuántos son enviables (sin opt-out ni sin teléfono)."""
    total = enviables = 0
    for c in audiencia(org, incluir_ids, excluir_ids):
        total += 1
        enviables += not _bloqueo(c)
    return {"total": total, "enviables": enviables, "omitidos": total - enviables}


def variante_de(campana_id: int, contacto_id: int, porcentaje_b: int) -> str:
    """Asignación A/B determinista: el mismo contacto siempre cae en la misma variante."""
    return "B" if zlib.crc32(f"{campana_id}:{contacto_id}".encode()) % 100 < porcentaje_b else "A"


def zona_de(contacto: Contact, reglas: dict[str, str], zona_org: str) -> ZoneInfo:
    """Zona del contacto: regla por país en BD, si no la de la organización, si no UTC."""
    for nombre in (reglas.get((contacto.pais or "").strip().casefold()), zona_org):
        if not nombre:
            continue
        try:
            return ZoneInfo(nombre)
        except ZoneInfoNotFoundError:
            continue
    return ZoneInfo("UTC")


def proximo_envio_local(base: datetime, hora, zona: ZoneInfo) -> datetime:
    """Primer instante >= base en que en `zona` son las `hora`."""
    local = base.astimezone(zona).replace(
        hour=hora.hour, minute=hora.minute, second=0, microsecond=0
    )
    if local < base:
        local = (local.replace(tzinfo=None) + timedelta(days=1)).replace(tzinfo=zona)
    return local.astimezone(ZoneInfo("UTC"))


def preparar_campana(campana: Campaign) -> int:
    """Materializa destinatarios (idempotente). Opt-out/sin teléfono quedan como omitidos."""
    qs = audiencia(
        campana.organizacion,
        list(campana.etiquetas.values_list("id", flat=True)),
        list(campana.etiquetas_excluir.values_list("id", flat=True)),
    )
    reglas = {
        r.pais.strip().casefold(): r.zona_horaria
        for r in ZonaHorariaRegla.objects.filter(organizacion=campana.organizacion)
    }
    base = max(campana.programada_en or timezone.now(), timezone.now())
    ab = campana.plantilla_b_id is not None
    nuevos = []
    for c in qs:
        motivo = _bloqueo(c)
        nuevos.append(
            CampaignRecipient(
                campana=campana,
                contacto=c,
                estado=CampaignRecipient.Estado.OMITIDO if motivo else CampaignRecipient.Estado.PENDIENTE,
                error=motivo,
                variante=variante_de(campana.id, c.id, campana.porcentaje_b) if ab else "A",
                proximo_intento_en=(
                    proximo_envio_local(
                        base, campana.hora_envio_local,
                        zona_de(c, reglas, campana.organizacion.zona_horaria),
                    )
                    if campana.hora_envio_local and not motivo else None
                ),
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
        .select_related("canal", "plantilla", "plantilla_b", "organizacion")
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
                    plantilla = campana.plantilla_b if d.variante == "B" else campana.plantilla
                    ok, err, ext_id = _enviar(campana.canal, d.contacto, plantilla, campana.mensaje)
                    d.intentos += 1
                    if ok:
                        d.estado, d.enviado_en, d.error = CampaignRecipient.Estado.ENVIADO, timezone.now(), ""
                        d.external_message_id = ext_id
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


_RANGO_ENTREGA = {"": 0, "entregado": 1, "leido": 2}


def registrar_estado_entrega(org, external_message_id: str, estado: str) -> bool:
    """Webhook de estado sobre un envío de campaña. El estado solo avanza (leído no vuelve a entregado)."""
    d = (
        CampaignRecipient.objects.filter(
            campana__organizacion=org, external_message_id=external_message_id
        ).first()
        if external_message_id else None
    )
    if not d:
        return False
    if estado == "fallido" or _RANGO_ENTREGA.get(estado, -1) > _RANGO_ENTREGA.get(d.entrega, 0):
        d.entrega = estado
        d.save(update_fields=["entrega"])
    return True


def metricas_campana(campana: Campaign) -> dict:
    """Enviados / entregados / leídos / fallidos / respondidos, total y por variante A/B.

    Acumulativo: un leído cuenta también como entregado y enviado. Respondido: el contacto
    escribió por el canal de la campaña después de recibirla.
    """
    filas = list(
        campana.destinatarios.exclude(estado__in=["pendiente", "omitido"])
        .select_related("contacto")
        .values("variante", "estado", "entrega", "enviado_en", "contacto__whatsapp_id", "contacto__telefono")
    )
    ultimo = dict(
        Message.objects.filter(
            organizacion=campana.organizacion, conversacion__canal=campana.canal,
            direccion=Message.Direccion.ENTRANTE,
            creado_en__gte=campana.iniciada_en or campana.creado_en,
        )
        .values_list("conversacion__contacto_external_id")
        .annotate(u=Max("creado_en"))
    )
    vacio = lambda: {"enviados": 0, "entregados": 0, "leidos": 0, "fallidos": 0, "respondidos": 0}  # noqa: E731
    out = {"total": vacio(), "por_variante": {}}
    for f in filas:
        grupos = [out["total"], out["por_variante"].setdefault(f["variante"], vacio())]
        for g in grupos:
            if f["estado"] == "fallido" or f["entrega"] == "fallido":
                g["fallidos"] += 1
                continue
            g["enviados"] += 1
            g["entregados"] += f["entrega"] in ("entregado", "leido")
            g["leidos"] += f["entrega"] == "leido"
            dest = _destinatario_de(f["contacto__whatsapp_id"], f["contacto__telefono"])
            if f["enviado_en"] and ultimo.get(dest) and ultimo[dest] > f["enviado_en"]:
                g["respondidos"] += 1
    return out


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
            ok, _, _ = _enviar(ins.secuencia.canal, ins.contacto, paso.plantilla, paso.mensaje)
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

    qs = CsatResponse.objects.filter(organizacion=org, tipo=TipoEncuesta.CSAT)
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


def _valor_encuesta(tipo: str, n: int, suma: int, prom: int, det: int) -> float | None:
    """CSAT: promedio 1–5. NPS: % promotores (9–10) − % detractores (0–6)."""
    if not n:
        return None
    if tipo == TipoEncuesta.NPS:
        return round(100 * (prom - det) / n, 1)
    return round(suma / n, 2)


def tendencia_encuestas(org, tipo=TipoEncuesta.CSAT, desde=None, hasta=None, agrupar="semana") -> dict:
    """Tendencia de CSAT/NPS por periodo (semana|mes), global y por asesor de la conversación."""
    from apps.campaigns.models import CsatResponse

    qs = CsatResponse.objects.filter(organizacion=org, tipo=tipo)
    if desde:
        qs = qs.filter(creado_en__date__gte=desde)
    if hasta:
        qs = qs.filter(creado_en__date__lte=hasta)
    trunc = TruncMonth if agrupar == "mes" else TruncWeek
    filas = (
        qs.annotate(periodo=trunc("creado_en"))
        .values("periodo", asesor=F("conversacion__asignado_a__nombre_completo"))
        .annotate(
            n=Count("id"), suma=Sum("puntaje"),
            prom=Count("id", filter=Q(puntaje__gte=9)), det=Count("id", filter=Q(puntaje__lte=6)),
        )
        .order_by("periodo")
    )
    acum: dict = {}  # (asesor|None, periodo|None) → [n, suma, prom, det]
    for f in filas:
        for k in ((None, f["periodo"]), (f["asesor"] or "", f["periodo"]), (f["asesor"] or "", None), (None, None)):
            a = acum.setdefault(k, [0, 0, 0, 0])
            for i, v in enumerate((f["n"], f["suma"], f["prom"], f["det"])):
                a[i] += v

    def punto(a):
        return {"respuestas": a[0], "valor": _valor_encuesta(tipo, *a)}

    periodos = sorted(p for (a, p) in acum if a is None and p is not None)
    asesores = sorted(a for (a, p) in acum if a is not None and p is None)
    return {
        "tipo": tipo,
        "agrupar": agrupar,
        "general": punto(acum.get((None, None), [0, 0, 0, 0])),
        "por_periodo": [{"periodo": p.date(), **punto(acum[(None, p)])} for p in periodos],
        "por_asesor": [
            {
                "asesor": a or None,
                **punto(acum[(a, None)]),
                "serie": [
                    {"periodo": p.date(), **punto(acum[(a, p)])} for p in periodos if (a, p) in acum
                ],
            }
            for a in asesores
        ],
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
