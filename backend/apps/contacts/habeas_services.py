import csv
import hashlib
import importlib
import json
from io import StringIO

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.contacts.models import Contact, CustomFieldDefinition, HabeasDataRecord, HabeasDataRequest
from apps.contacts.services import format_date_ddmmyyyy, format_dt_ddmmyyyy
from apps.core.audit import obtener_ip_cliente, registrar_evento_seguridad


def _lazy_import(module_path: str):
    """Importa un módulo de otra app de forma perezosa para evitar acoplamiento duro."""
    try:
        return importlib.import_module(module_path)
    except Exception:
        return None


def _iso(dt) -> str | None:
    if not dt:
        return None
    if hasattr(dt, "isoformat"):
        return dt.isoformat()
    return str(dt)


def _match_conversations_queryset(Conversation, contact: Contact):
    """Construye el queryset de conversaciones asociadas al contacto por referencia o identificadores."""
    q = Q(contacto_id_ref=contact.id)
    ext_ids = [
        val.strip()
        for val in (
            contact.whatsapp_id,
            contact.facebook_psid,
            contact.instagram_handle,
            contact.correo,
            contact.telefono,
        )
        if val and val.strip()
    ]
    if ext_ids:
        q |= Q(contacto_external_id__in=ext_ids)
    if contact.telefono and contact.telefono.strip():
        q |= Q(contacto_telefono=contact.telefono.strip())
    return Conversation.objects.filter(organizacion_id=contact.organizacion_id).filter(q).distinct()


def fetch_contact_conversations(contact: Contact) -> list[dict]:
    """Obtiene conversaciones y mensajes del contacto mediante interfaz perezosa con apps.inbox."""
    inbox_services = _lazy_import("apps.inbox.services")
    if inbox_services and callable(getattr(inbox_services, "exportar_conversaciones_contacto", None)):
        return inbox_services.exportar_conversaciones_contacto(contact)

    inbox_models = _lazy_import("apps.inbox.models")
    if not inbox_models:
        return []

    Conversation = getattr(inbox_models, "Conversation", None)
    if not Conversation:
        return []

    qs = (
        _match_conversations_queryset(Conversation, contact)
        .select_related("canal", "departamento", "asignado_a")
        .prefetch_related("mensajes", "mensajes__autor_usuario", "notas_internas", "notas_internas__autor")
        .order_by("creado_en", "id")
    )

    conversations: list[dict] = []
    for conv in qs:
        mensajes = []
        for msg in conv.mensajes.all():
            mensajes.append(
                {
                    "id": msg.id,
                    "direccion": msg.direccion,
                    "tipo": msg.tipo,
                    "contenido": msg.contenido,
                    "media_mime": msg.media_mime,
                    "media_url": msg.media_url,
                    "estado_entrega": msg.estado_entrega,
                    "es_bot": msg.es_bot,
                    "autor": (
                        msg.autor_usuario.nombre_completo or msg.autor_usuario.email
                        if msg.autor_usuario_id
                        else None
                    ),
                    "creado_en": _iso(msg.creado_en),
                    "creado_en_legible": format_dt_ddmmyyyy(msg.creado_en),
                }
            )
        notas = []
        for nota in conv.notas_internas.all():
            notas.append(
                {
                    "id": nota.id,
                    "contenido": nota.contenido,
                    "autor": (
                        nota.autor.nombre_completo or nota.autor.email if nota.autor_id else None
                    ),
                    "creado_en": _iso(nota.creado_en),
                    "creado_en_legible": format_dt_ddmmyyyy(nota.creado_en),
                }
            )
        conversations.append(
            {
                "id": conv.id,
                "canal": conv.canal.nombre if conv.canal_id else "",
                "canal_tipo": conv.canal.tipo if conv.canal_id else "",
                "estado": conv.estado,
                "prioridad": conv.prioridad,
                "asunto": conv.asunto,
                "contacto_nombre": conv.contacto_nombre,
                "contacto_telefono": conv.contacto_telefono,
                "contacto_external_id": conv.contacto_external_id,
                "departamento": conv.departamento.nombre if conv.departamento_id else None,
                "asignado_a": (
                    conv.asignado_a.nombre_completo or conv.asignado_a.email
                    if conv.asignado_a_id
                    else None
                ),
                "creado_en": _iso(conv.creado_en),
                "creado_en_legible": format_dt_ddmmyyyy(conv.creado_en),
                "ultimo_mensaje_en": _iso(conv.ultimo_mensaje_en),
                "ultimo_mensaje_en_legible": format_dt_ddmmyyyy(conv.ultimo_mensaje_en),
                "mensajes": mensajes,
                "notas_internas": notas,
            }
        )
    return conversations


def fetch_contact_crm_data(contact: Contact) -> list[dict]:
    """Obtiene casos y actividades CRM del contacto mediante interfaz perezosa."""
    crm_models = _lazy_import("apps.crm.models")
    if not crm_models:
        return []
    Case = getattr(crm_models, "Case", None)
    if not Case:
        return []

    qs = (
        Case.objects.filter(organizacion_id=contact.organizacion_id, contacto=contact)
        .select_related("tablero", "etapa", "departamento", "asignado_a")
        .prefetch_related("actividades", "actividades__tipo")
        .order_by("-creado_en", "-id")
    )
    cases: list[dict] = []
    for c in qs:
        actividades = [
            {
                "id": a.id,
                "tipo": a.tipo.nombre if a.tipo_id else "",
                "resumen": a.resumen,
                "estado": a.estado,
                "fecha_vencimiento": _iso(a.fecha_vencimiento),
                "fecha_vencimiento_legible": format_date_ddmmyyyy(a.fecha_vencimiento),
            }
            for a in c.actividades.all()
        ]
        cases.append(
            {
                "id": c.id,
                "codigo": c.codigo,
                "titulo": c.titulo,
                "descripcion": c.descripcion,
                "tablero": c.tablero.nombre if c.tablero_id else "",
                "etapa": c.etapa.nombre if c.etapa_id else "",
                "prioridad": c.prioridad,
                "departamento": c.departamento.nombre if c.departamento_id else None,
                "asignado_a": (
                    c.asignado_a.nombre_completo or c.asignado_a.email if c.asignado_a_id else None
                ),
                "creado_en": _iso(c.creado_en),
                "creado_en_legible": format_dt_ddmmyyyy(c.creado_en),
                "cerrado_en": _iso(c.cerrado_en),
                "actividades": actividades,
            }
        )
    return cases


def fetch_contact_campaigns(contact: Contact) -> dict:
    """Obtiene envíos de campañas y secuencias del contacto mediante interfaz perezosa."""
    camp_models = _lazy_import("apps.campaigns.models")
    if not camp_models:
        return {"envios": [], "secuencias": []}

    CampaignRecipient = getattr(camp_models, "CampaignRecipient", None)
    SequenceEnrollment = getattr(camp_models, "SequenceEnrollment", None)

    envios = []
    if CampaignRecipient:
        for r in CampaignRecipient.objects.filter(contacto=contact).select_related("campana"):
            envios.append(
                {
                    "id": r.id,
                    "campana": r.campana.nombre,
                    "estado": r.estado,
                    "enviado_en": _iso(r.enviado_en),
                    "enviado_en_legible": format_dt_ddmmyyyy(r.enviado_en),
                }
            )

    secuencias = []
    if SequenceEnrollment:
        for s in SequenceEnrollment.objects.filter(contacto=contact).select_related("secuencia"):
            secuencias.append(
                {
                    "id": s.id,
                    "secuencia": s.secuencia.nombre,
                    "estado": s.estado,
                    "paso_actual": s.paso_actual,
                    "proximo_envio_en": _iso(s.proximo_envio_en),
                }
            )
    return {"envios": envios, "secuencias": secuencias}


def build_contact_habeas_export_payload(contact: Contact) -> dict:
    """Construye el paquete completo de portabilidad Habeas Data de un contacto."""
    dyn_defs = list(
        CustomFieldDefinition.objects.filter(
            organizacion_id=contact.organizacion_id,
            entidad=CustomFieldDefinition.Entidad.CONTACTO,
            activo=True,
        ).order_by("orden", "id")
    )
    dyn_values = contact.campos_dinamicos or {}
    campos_dinamicos = []
    for d in dyn_defs:
        val = dyn_values.get(d.clave)
        if d.tipo == CustomFieldDefinition.TipoDato.FECHA and val:
            display_val = format_date_ddmmyyyy(val)
        elif d.tipo == CustomFieldDefinition.TipoDato.BOOLEANO and isinstance(val, bool):
            display_val = "Sí" if val else "No"
        else:
            display_val = val
        campos_dinamicos.append(
            {
                "clave": d.clave,
                "etiqueta": d.etiqueta,
                "valor": display_val,
            }
        )

    consentimientos = [
        {
            "id": r.id,
            "estado": r.estado,
            "canal": r.canal,
            "fuente": r.fuente,
            "evidencia": r.evidencia,
            "ip": r.ip,
            "registrado_por": (
                r.registrado_por.nombre_completo or r.registrado_por.email
                if r.registrado_por_id
                else None
            ),
            "creado_en": _iso(r.creado_en),
            "creado_en_legible": format_dt_ddmmyyyy(r.creado_en),
        }
        for r in contact.historial_habeas_data.select_related("registrado_por").order_by(
            "-creado_en", "-id"
        )
    ]

    solicitudes = [
        {
            "id": s.id,
            "codigo": s.codigo,
            "tipo": s.tipo,
            "estado": s.estado,
            "canal_solicitud": s.canal_solicitud,
            "fecha_limite": _iso(s.fecha_limite),
            "fecha_limite_legible": format_date_ddmmyyyy(s.fecha_limite),
            "motivo": s.motivo,
            "creado_en": _iso(s.creado_en),
            "creado_en_legible": format_dt_ddmmyyyy(s.creado_en),
        }
        for s in contact.solicitudes_habeas_data.order_by("-creado_en", "-id")
    ]

    conversaciones = fetch_contact_conversations(contact)
    casos_crm = fetch_contact_crm_data(contact)
    campanas = fetch_contact_campaigns(contact)

    now = timezone.now()
    return {
        "meta": {
            "organizacion": contact.organizacion.nombre,
            "generado_en": _iso(now),
            "generado_en_legible": format_dt_ddmmyyyy(now),
            "contacto_id": contact.id,
        },
        "contacto": {
            "id": contact.id,
            "nombre": contact.nombre,
            "apellido": contact.apellido,
            "nombre_completo": contact.nombre_completo,
            "correo": contact.correo,
            "telefono": contact.telefono,
            "whatsapp_id": contact.whatsapp_id,
            "instagram_handle": contact.instagram_handle,
            "facebook_psid": contact.facebook_psid,
            "organizacion_aliada": (
                contact.organizacion_aliada.nombre if contact.organizacion_aliada_id else None
            ),
            "cargo": contact.cargo,
            "ciudad": contact.ciudad,
            "pais": contact.pais,
            "canal_origen": contact.canal_origen,
            "etiquetas": [t.nombre for t in contact.etiquetas.all()],
            "campos_dinamicos": campos_dinamicos,
            "notas": contact.notas,
            "habeas_data_estado": contact.habeas_data_estado,
            "habeas_data_fecha": _iso(contact.habeas_data_fecha),
            "habeas_data_fecha_legible": format_dt_ddmmyyyy(contact.habeas_data_fecha),
            "habeas_data_canal": contact.habeas_data_canal,
            "habeas_data_nota": contact.habeas_data_nota,
            "creado_en": _iso(contact.creado_en),
            "creado_en_legible": format_dt_ddmmyyyy(contact.creado_en),
            "actualizado_en": _iso(contact.actualizado_en),
            "actualizado_en_legible": format_dt_ddmmyyyy(contact.actualizado_en),
        },
        "consentimientos": consentimientos,
        "solicitudes_habeas_data": solicitudes,
        "conversaciones": conversaciones,
        "casos_crm": casos_crm,
        "campanas": campanas,
    }


def render_contact_habeas_export(contact: Contact, formato: str = "json") -> tuple[bytes, str, str, dict]:
    """Genera el archivo exportable (JSON o CSV) y retorna (bytes, content_type, filename, resumen)."""
    payload = build_contact_habeas_export_payload(contact)
    fmt = (formato or "json").lower().strip()
    if fmt not in ("json", "csv"):
        raise ValidationError({"formato": ["Formato inválido. Usa 'json' o 'csv'."]})

    mensajes_total = sum(len(c.get("mensajes", [])) for c in payload["conversaciones"])
    resumen = {
        "formato": fmt,
        "consentimientos": len(payload["consentimientos"]),
        "conversaciones": len(payload["conversaciones"]),
        "mensajes": mensajes_total,
        "casos_crm": len(payload["casos_crm"]),
        "envios_campana": len(payload["campanas"]["envios"]),
    }

    if fmt == "csv":
        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "seccion",
                "entidad_id",
                "fecha",
                "canal_o_fuente",
                "estado_o_direccion",
                "autor_o_remitente",
                "campo_o_asunto",
                "valor_o_contenido",
            ]
        )

        c = payload["contacto"]
        base_fields = [
            ("nombre_completo", c["nombre_completo"]),
            ("correo", c["correo"]),
            ("telefono", c["telefono"]),
            ("whatsapp_id", c["whatsapp_id"]),
            ("instagram_handle", c["instagram_handle"]),
            ("facebook_psid", c["facebook_psid"]),
            ("organizacion_aliada", c["organizacion_aliada"] or ""),
            ("cargo", c["cargo"]),
            ("ciudad", c["ciudad"]),
            ("pais", c["pais"]),
            ("etiquetas", ", ".join(c["etiquetas"])),
            ("habeas_data_estado", c["habeas_data_estado"]),
            ("habeas_data_fecha", c["habeas_data_fecha_legible"]),
            ("notas", c["notas"]),
        ]
        for campo, val in base_fields:
            writer.writerow(
                [
                    "CONTACTO",
                    c["id"],
                    c["creado_en_legible"],
                    c["canal_origen"],
                    c["habeas_data_estado"],
                    "",
                    campo,
                    val,
                ]
            )
        for dyn in c["campos_dinamicos"]:
            writer.writerow(
                [
                    "CAMPO_DINAMICO",
                    c["id"],
                    "",
                    "",
                    "",
                    "",
                    dyn["etiqueta"],
                    "" if dyn["valor"] is None else str(dyn["valor"]),
                ]
            )
        for rec in payload["consentimientos"]:
            writer.writerow(
                [
                    "CONSENTIMIENTO",
                    rec["id"],
                    rec["creado_en_legible"],
                    f"{rec['canal']} ({rec['fuente']})" if rec["fuente"] else rec["canal"],
                    rec["estado"],
                    rec["registrado_por"] or "Sistema",
                    rec["ip"] or "",
                    rec["evidencia"],
                ]
            )
        for sol in payload["solicitudes_habeas_data"]:
            writer.writerow(
                [
                    "SOLICITUD_HABEAS_DATA",
                    sol["codigo"],
                    sol["creado_en_legible"],
                    sol["canal_solicitud"],
                    sol["estado"],
                    "",
                    f"{sol['tipo']} (límite {sol['fecha_limite_legible']})",
                    sol["motivo"],
                ]
            )
        for conv in payload["conversaciones"]:
            writer.writerow(
                [
                    "CONVERSACION",
                    conv["id"],
                    conv["creado_en_legible"],
                    f"{conv['canal']} ({conv['canal_tipo']})",
                    conv["estado"],
                    conv["asignado_a"] or "",
                    conv["asunto"] or conv["contacto_nombre"],
                    f"Último mensaje: {conv['ultimo_mensaje_en_legible']}",
                ]
            )
            for msg in conv["mensajes"]:
                writer.writerow(
                    [
                        "MENSAJE",
                        msg["id"],
                        msg["creado_en_legible"],
                        conv["canal"],
                        msg["direccion"],
                        msg["autor"] or ("Bot" if msg["es_bot"] else conv["contacto_nombre"]),
                        f"Conv #{conv['id']} ({msg['tipo']})",
                        msg["contenido"],
                    ]
                )
            for nota in conv["notas_internas"]:
                writer.writerow(
                    [
                        "NOTA_INTERNA",
                        nota["id"],
                        nota["creado_en_legible"],
                        conv["canal"],
                        "interna",
                        nota["autor"] or "",
                        f"Conv #{conv['id']}",
                        nota["contenido"],
                    ]
                )
        for caso in payload["casos_crm"]:
            writer.writerow(
                [
                    "CASO_CRM",
                    caso["codigo"],
                    caso["creado_en_legible"],
                    caso["tablero"],
                    caso["etapa"],
                    caso["asignado_a"] or "",
                    caso["titulo"],
                    caso["descripcion"],
                ]
            )
            for act in caso["actividades"]:
                writer.writerow(
                    [
                        "ACTIVIDAD_CRM",
                        act["id"],
                        act["fecha_vencimiento_legible"],
                        caso["codigo"],
                        act["estado"],
                        "",
                        act["tipo"],
                        act["resumen"],
                    ]
                )
        for env in payload["campanas"]["envios"]:
            writer.writerow(
                [
                    "CAMPANA",
                    env["id"],
                    env["enviado_en_legible"],
                    env["campana"],
                    env["estado"],
                    "",
                    "Envío campaña",
                    "",
                ]
            )

        content = buf.getvalue().encode("utf-8-sig")
        resumen["sha256"] = hashlib.sha256(content).hexdigest()
        return content, "text/csv; charset=utf-8", f"habeas_data_contacto_{contact.id}.csv", resumen

    content = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    resumen["sha256"] = hashlib.sha256(content).hexdigest()
    return (
        content,
        "application/json; charset=utf-8",
        f"habeas_data_contacto_{contact.id}.json",
        resumen,
    )


def _anonymize_cross_app_data(contact: Contact) -> dict:
    """Anonimiza referencias PII en inbox, campañas y flujos usando interfaces perezosas."""
    conv_count = 0
    inbox_services = _lazy_import("apps.inbox.services")
    if inbox_services and callable(getattr(inbox_services, "anonimizar_conversaciones_contacto", None)):
        conv_count = int(inbox_services.anonimizar_conversaciones_contacto(contact) or 0)
    else:
        inbox_models = _lazy_import("apps.inbox.models")
        if inbox_models:
            Conversation = getattr(inbox_models, "Conversation", None)
            if Conversation:
                convs = list(_match_conversations_queryset(Conversation, contact))
                for conv in convs:
                    conv.contacto_nombre = f"Contacto Anonimizado #{contact.id}"
                    conv.contacto_telefono = ""
                    conv.contacto_external_id = f"anon-{contact.id}-{conv.id}"
                    conv.contacto_avatar_url = ""
                    conv.estado = "cerrada"
                    conv.bot_pausado = True
                    conv.save(
                        update_fields=[
                            "contacto_nombre",
                            "contacto_telefono",
                            "contacto_external_id",
                            "contacto_avatar_url",
                            "estado",
                            "bot_pausado",
                            "actualizado_en",
                        ]
                    )
                conv_count = len(convs)

    seq_stopped = 0
    camp_models = _lazy_import("apps.campaigns.models")
    if camp_models:
        SequenceEnrollment = getattr(camp_models, "SequenceEnrollment", None)
        if SequenceEnrollment:
            seq_stopped = SequenceEnrollment.objects.filter(
                contacto=contact, estado="activa"
            ).update(estado="detenida")

    flow_runs_cleared = 0
    flows_models = _lazy_import("apps.flows.models")
    if flows_models:
        FlowRun = getattr(flows_models, "FlowRun", None)
        if FlowRun:
            flow_runs_cleared = FlowRun.objects.filter(
                contacto_id=contact.id, flow__organizacion_id=contact.organizacion_id
            ).update(contacto_id=None, contexto={})

    return {
        "conversaciones_anonimizadas": conv_count,
        "secuencias_detenidas": seq_stopped,
        "flujos_limpiados": flow_runs_cleared,
    }


def _delete_cross_app_data(contact: Contact) -> dict:
    """Elimina datos vinculados en inbox, crm y flujos mediante interfaces perezosas."""
    conv_deleted = 0
    inbox_services = _lazy_import("apps.inbox.services")
    if inbox_services and callable(getattr(inbox_services, "eliminar_conversaciones_contacto", None)):
        conv_deleted = int(inbox_services.eliminar_conversaciones_contacto(contact) or 0)
    else:
        inbox_models = _lazy_import("apps.inbox.models")
        if inbox_models:
            Conversation = getattr(inbox_models, "Conversation", None)
            if Conversation:
                qs = _match_conversations_queryset(Conversation, contact)
                conv_deleted = qs.count()
                if conv_deleted:
                    qs.delete()

    cases_deleted = 0
    crm_models = _lazy_import("apps.crm.models")
    if crm_models:
        Case = getattr(crm_models, "Case", None)
        if Case:
            case_qs = Case.objects.filter(organizacion_id=contact.organizacion_id, contacto=contact)
            cases_deleted = case_qs.count()
            if cases_deleted:
                case_qs.delete()

    flow_runs_cleared = 0
    flows_models = _lazy_import("apps.flows.models")
    if flows_models:
        FlowRun = getattr(flows_models, "FlowRun", None)
        if FlowRun:
            flow_runs_cleared = FlowRun.objects.filter(
                contacto_id=contact.id, flow__organizacion_id=contact.organizacion_id
            ).update(contacto_id=None, contexto={})

    return {
        "conversaciones_eliminadas": conv_deleted,
        "casos_eliminados": cases_deleted,
        "flujos_limpiados": flow_runs_cleared,
    }


def approve_habeas_request(
    req: HabeasDataRequest,
    *,
    user,
    decision_nota: str = "",
    request=None,
) -> HabeasDataRequest:
    if req.estado != HabeasDataRequest.Estado.PENDIENTE:
        raise ValidationError(
            {"estado": ["Solo se pueden aprobar solicitudes en estado pendiente."]}
        )
    req.estado = HabeasDataRequest.Estado.APROBADA
    req.aprobado_por = user
    req.aprobada_en = timezone.now()
    if decision_nota:
        req.decision_nota = decision_nota
    req.save(
        update_fields=["estado", "aprobado_por", "aprobada_en", "decision_nota", "actualizado_en"]
    )
    registrar_evento_seguridad(
        request,
        usuario=user,
        organizacion=req.organizacion,
        evento="HABEAS_DATA_REQUEST_APPROVED",
        detalle={
            "solicitud_id": req.id,
            "codigo": req.codigo,
            "tipo": req.tipo,
            "contacto_id": req.contacto_id_snapshot,
        },
    )
    return req


def reject_habeas_request(
    req: HabeasDataRequest,
    *,
    user,
    decision_nota: str,
    request=None,
) -> HabeasDataRequest:
    if req.estado not in (
        HabeasDataRequest.Estado.PENDIENTE,
        HabeasDataRequest.Estado.APROBADA,
    ):
        raise ValidationError(
            {"estado": ["Solo se pueden rechazar solicitudes pendientes o aprobadas."]}
        )
    req.estado = HabeasDataRequest.Estado.RECHAZADA
    req.aprobado_por = user
    req.rechazada_en = timezone.now()
    req.decision_nota = decision_nota
    req.save(
        update_fields=[
            "estado",
            "aprobado_por",
            "rechazada_en",
            "decision_nota",
            "actualizado_en",
        ]
    )
    registrar_evento_seguridad(
        request,
        usuario=user,
        organizacion=req.organizacion,
        evento="HABEAS_DATA_REQUEST_REJECTED",
        detalle={
            "solicitud_id": req.id,
            "codigo": req.codigo,
            "tipo": req.tipo,
            "contacto_id": req.contacto_id_snapshot,
            "motivo": decision_nota,
        },
    )
    return req


def cancel_habeas_request(
    req: HabeasDataRequest,
    *,
    user,
    decision_nota: str = "",
    request=None,
) -> HabeasDataRequest:
    if req.estado != HabeasDataRequest.Estado.PENDIENTE:
        raise ValidationError(
            {"estado": ["Solo se pueden cancelar solicitudes en estado pendiente."]}
        )
    req.estado = HabeasDataRequest.Estado.CANCELADA
    if decision_nota:
        req.decision_nota = decision_nota
    req.save(update_fields=["estado", "decision_nota", "actualizado_en"])
    registrar_evento_seguridad(
        request,
        usuario=user,
        organizacion=req.organizacion,
        evento="HABEAS_DATA_REQUEST_CANCELLED",
        detalle={
            "solicitud_id": req.id,
            "codigo": req.codigo,
            "tipo": req.tipo,
            "contacto_id": req.contacto_id_snapshot,
        },
    )
    return req


def execute_habeas_request(
    req: HabeasDataRequest,
    *,
    user,
    formato: str | None = None,
    request=None,
) -> tuple[HabeasDataRequest, tuple[bytes, str, str] | None]:
    """Ejecuta una solicitud Habeas Data aprobada (exportar, anonimizar o eliminar)."""
    if req.estado not in (
        HabeasDataRequest.Estado.APROBADA,
        HabeasDataRequest.Estado.COMPLETADA,
    ):
        raise ValidationError(
            {"estado": ["La solicitud debe estar aprobada antes de ejecutarse."]}
        )

    if req.estado == HabeasDataRequest.Estado.COMPLETADA:
        if req.tipo != HabeasDataRequest.Tipo.EXPORTAR:
            raise ValidationError({"estado": ["Esta solicitud ya fue ejecutada anteriormente."]})

    contact = req.contacto
    if not contact:
        raise ValidationError(
            {"contacto": ["El contacto asociado ya fue eliminado del sistema."]}
        )

    if req.tipo == HabeasDataRequest.Tipo.EXPORTAR:
        fmt = (formato or req.formato_exportacion or "json").lower()
        content, content_type, filename, resumen = render_contact_habeas_export(contact, formato=fmt)
        if req.estado != HabeasDataRequest.Estado.COMPLETADA:
            req.estado = HabeasDataRequest.Estado.COMPLETADA
            req.ejecutado_por = user
            req.completada_en = timezone.now()
            req.resultado_resumen = resumen
            req.save(
                update_fields=[
                    "estado",
                    "ejecutado_por",
                    "completada_en",
                    "resultado_resumen",
                    "actualizado_en",
                ]
            )
        registrar_evento_seguridad(
            request,
            usuario=user,
            organizacion=req.organizacion,
            evento="HABEAS_DATA_EXPORTED",
            detalle={
                "solicitud_id": req.id,
                "codigo": req.codigo,
                "contacto_id": contact.id,
                **resumen,
            },
        )
        return req, (content, content_type, filename)

    if req.tipo == HabeasDataRequest.Tipo.ANONIMIZAR:
        with transaction.atomic():
            cid = contact.id
            cross_resumen = _anonymize_cross_app_data(contact)
            now = timezone.now()

            contact.nombre = "Contacto"
            contact.apellido = f"Anonimizado #{cid}"
            contact.correo = ""
            contact.telefono = ""
            contact.whatsapp_id = ""
            contact.instagram_handle = ""
            contact.facebook_psid = ""
            contact.cargo = ""
            contact.ciudad = ""
            contact.pais = ""
            contact.notas = "[Datos personales anonimizados por solicitud Habeas Data]"
            contact.campos_dinamicos = {}
            contact.habeas_data_estado = Contact.HabeasDataEstado.OPT_OUT
            contact.habeas_data_fecha = now
            contact.habeas_data_canal = req.canal_solicitud or "habeas_data"
            contact.habeas_data_nota = f"Anonimizado por solicitud {req.codigo}"[:255]
            contact.activo = False
            contact.save()
            contact.etiquetas.clear()

            # Limpiar PII del historial histórico de django-simple-history
            contact.history.update(
                nombre="Contacto",
                apellido=f"Anonimizado #{cid}",
                nombre_completo=f"Contacto Anonimizado #{cid}",
                correo="",
                telefono="",
                whatsapp_id="",
                instagram_handle="",
                facebook_psid="",
                cargo="",
                ciudad="",
                pais="",
                notas="[Anonimizado]",
                campos_dinamicos={},
            )

            HabeasDataRecord.objects.create(
                organizacion=contact.organizacion,
                contacto=contact,
                estado=Contact.HabeasDataEstado.OPT_OUT,
                canal=req.canal_solicitud or "habeas_data",
                fuente=f"solicitud:{req.codigo}",
                evidencia=f"Anonimización ejecutada según solicitud {req.codigo}",
                registrado_por=user,
                ip=obtener_ip_cliente(request),
            )

            resumen = {"contacto_id": cid, "accion": "anonimizado", **cross_resumen}
            req.contacto_resumen = f"Contacto Anonimizado #{cid}"
            req.solicitante_nombre = "[Anonimizado]"
            req.solicitante_identificacion = "[Anonimizado]"
            req.estado = HabeasDataRequest.Estado.COMPLETADA
            req.ejecutado_por = user
            req.completada_en = now
            req.resultado_resumen = resumen
            req.save(
                update_fields=[
                    "contacto_resumen",
                    "solicitante_nombre",
                    "solicitante_identificacion",
                    "estado",
                    "ejecutado_por",
                    "completada_en",
                    "resultado_resumen",
                    "actualizado_en",
                ]
            )

        registrar_evento_seguridad(
            request,
            usuario=user,
            organizacion=req.organizacion,
            evento="HABEAS_DATA_ANONYMIZED",
            detalle={"solicitud_id": req.id, "codigo": req.codigo, **resumen},
        )
        return req, None

    # ELIMINAR
    with transaction.atomic():
        cid = contact.id
        org = req.organizacion
        cross_resumen = _delete_cross_app_data(contact)
        hd_records_deleted = contact.historial_habeas_data.count()
        contact.history.all().delete()
        contact.delete()

        now = timezone.now()
        resumen = {
            "contacto_id": cid,
            "accion": "eliminado",
            "registros_consentimiento_eliminados": hd_records_deleted,
            **cross_resumen,
        }
        HabeasDataRequest.objects.filter(
            organizacion=org, contacto_id_snapshot=cid
        ).exclude(pk=req.pk).update(
            contacto_resumen=f"Contacto eliminado #{cid}",
            solicitante_nombre="[Eliminado]",
            solicitante_identificacion="[Eliminado]",
        )
        req.contacto = None
        req.contacto_resumen = f"Contacto eliminado #{cid}"
        req.solicitante_nombre = "[Eliminado]"
        req.solicitante_identificacion = "[Eliminado]"
        req.estado = HabeasDataRequest.Estado.COMPLETADA
        req.ejecutado_por = user
        req.completada_en = now
        req.resultado_resumen = resumen
        req.save(
            update_fields=[
                "contacto",
                "contacto_resumen",
                "solicitante_nombre",
                "solicitante_identificacion",
                "estado",
                "ejecutado_por",
                "completada_en",
                "resultado_resumen",
                "actualizado_en",
            ]
        )

    registrar_evento_seguridad(
        request,
        usuario=user,
        organizacion=req.organizacion,
        evento="HABEAS_DATA_DELETED",
        detalle={"solicitud_id": req.id, "codigo": req.codigo, **resumen},
    )
    return req, None
