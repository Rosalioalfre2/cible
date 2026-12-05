from datetime import date, datetime, time

from django.utils import timezone

from apps.contacts.validators import parse_flexible_date
from apps.crm.models import Case, CaseActivity

FIELD_LABELS = {
    "titulo": "Título",
    "descripcion": "Descripción",
    "tablero_id": "Tablero",
    "etapa_id": "Etapa",
    "departamento_id": "Área",
    "asignado_a_id": "Responsable",
    "prioridad": "Prioridad",
    "fecha_limite": "Fecha límite",
    "cerrado_en": "Fecha de cierre",
    "organizacion_aliada_id": "Organización aliada",
}


def compute_case_semaphore(case: Case, hoy: date | None = None) -> tuple[str, dict | None]:
    """Calcula el semáforo agregado (vencida/hoy/futura/sin_actividades) y próxima actividad."""
    hoy = hoy or timezone.localdate()
    if hasattr(case, "_prefetched_pending_activities"):
        pendientes = case._prefetched_pending_activities
    else:
        pendientes = list(
            case.actividades.filter(estado=CaseActivity.Estado.PENDIENTE)
            .select_related("tipo", "asignado_a")
            .order_by("fecha_vencimiento", "hora_vencimiento", "id")
        )

    if not pendientes:
        return "sin_actividades", None

    # pendientes ya vienen ordenadas por fecha_vencimiento ascendente
    proxima = pendientes[0]
    if proxima.fecha_vencimiento < hoy:
        semaforo_agg = "vencida"
    elif proxima.fecha_vencimiento == hoy:
        semaforo_agg = "hoy"
    else:
        semaforo_agg = "futura"

    proxima_dict = {
        "id": proxima.id,
        "tipo_id": proxima.tipo_id,
        "tipo_nombre": proxima.tipo.nombre if proxima.tipo_id else "",
        "tipo_color": proxima.tipo.color if proxima.tipo_id else "#7c3aed",
        "resumen": proxima.resumen,
        "fecha_vencimiento": proxima.fecha_vencimiento.isoformat(),
        "hora_vencimiento": (
            proxima.hora_vencimiento.strftime("%H:%M") if proxima.hora_vencimiento else None
        ),
        "semaforo": semaforo_agg,
        "asignado_a_nombre": (
            (proxima.asignado_a.nombre_completo or proxima.asignado_a.email)
            if proxima.asignado_a_id
            else None
        ),
    }
    return semaforo_agg, proxima_dict


def _resolve_fk_display(
    field_name: str,
    val,
    stages_map: dict,
    boards_map: dict,
    deps_map: dict,
    users_map: dict,
):
    if val is None:
        return "Sin asignar"
    if field_name == "etapa_id":
        return stages_map.get(val, f"Etapa #{val}")
    if field_name == "tablero_id":
        return boards_map.get(val, f"Tablero #{val}")
    if field_name == "departamento_id":
        return deps_map.get(val, f"Área #{val}")
    if field_name == "asignado_a_id":
        return users_map.get(val, f"Usuario #{val}")
    if isinstance(val, datetime):
        local_dt = timezone.localtime(val) if timezone.is_aware(val) else val
        return local_dt.strftime("%d/%m/%Y %H:%M")
    return str(val)


def build_case_chatter(case: Case, categoria: str = "todo") -> list[dict]:
    """Chatter unificado: notas, diffs de django-simple-history, actividades y derivaciones."""
    items: list[dict] = []

    if categoria in ("todo", "nota"):
        notas = case.notas_chatter.select_related("autor").prefetch_related("menciones")
        for nota in notas:
            items.append(
                {
                    "id": f"nota-{nota.id}",
                    "categoria": "nota",
                    "subtipo": nota.tipo,
                    "fecha": nota.creado_en,
                    "autor_id": nota.autor_id,
                    "autor_nombre": (
                        (nota.autor.nombre_completo or nota.autor.email)
                        if nota.autor_id
                        else "Sistema"
                    ),
                    "titulo": nota.get_tipo_display(),
                    "descripcion": nota.cuerpo,
                    "detalle": {
                        "es_interna": nota.es_interna,
                        "menciones": [
                            {"id": u.id, "nombre": u.nombre_completo or u.email}
                            for u in nota.menciones.all()
                        ],
                    },
                }
            )

    if categoria in ("todo", "derivacion"):
        derivaciones = case.derivaciones.select_related(
            "departamento_origen",
            "departamento_destino",
            "usuario_origen",
            "usuario_destino",
            "derivado_por",
        )
        for deriv in derivaciones:
            orig_dep = (
                deriv.departamento_origen.nombre if deriv.departamento_origen_id else "Sin área"
            )
            dest_dep = deriv.departamento_destino.nombre
            items.append(
                {
                    "id": f"derivacion-{deriv.id}",
                    "categoria": "derivacion",
                    "subtipo": "derivacion_area",
                    "fecha": deriv.creado_en,
                    "autor_id": deriv.derivado_por_id,
                    "autor_nombre": (
                        (deriv.derivado_por.nombre_completo or deriv.derivado_por.email)
                        if deriv.derivado_por_id
                        else "Sistema"
                    ),
                    "titulo": f"Derivado de {orig_dep} a {dest_dep}",
                    "descripcion": deriv.motivo,
                    "detalle": {
                        "departamento_origen_id": deriv.departamento_origen_id,
                        "departamento_origen": orig_dep,
                        "departamento_destino_id": deriv.departamento_destino_id,
                        "departamento_destino": dest_dep,
                        "usuario_destino_id": deriv.usuario_destino_id,
                        "usuario_destino": (
                            (deriv.usuario_destino.nombre_completo or deriv.usuario_destino.email)
                            if deriv.usuario_destino_id
                            else None
                        ),
                    },
                }
            )

    if categoria in ("todo", "actividad"):
        actividades = case.actividades.select_related("tipo", "asignado_a", "creado_por", "completada_por")
        for act in actividades:
            items.append(
                {
                    "id": f"actividad-{act.id}",
                    "categoria": "actividad",
                    "subtipo": act.estado,
                    "fecha": act.completada_en or act.creado_en,
                    "autor_id": act.completada_por_id or act.creado_por_id,
                    "autor_nombre": (
                        (
                            (act.completada_por.nombre_completo or act.completada_por.email)
                            if act.completada_por_id
                            else (act.creado_por.nombre_completo or act.creado_por.email)
                        )
                        if (act.completada_por_id or act.creado_por_id)
                        else "Sistema"
                    ),
                    "titulo": f"Actividad ({act.tipo.nombre}): {act.resumen}",
                    "descripcion": act.resultado if act.estado == CaseActivity.Estado.COMPLETADA else act.nota,
                    "detalle": {
                        "actividad_id": act.id,
                        "estado": act.estado,
                        "semaforo": act.semaforo,
                        "fecha_vencimiento": act.fecha_vencimiento.isoformat(),
                    },
                }
            )

    if categoria in ("todo", "cambio"):
        history_list = list(
            case.history.select_related("history_user").order_by("history_date", "history_id")
        )
        # Pre-cargar mapas legibles para FK diffs
        from apps.core.models import Department, User
        from apps.crm.models import Board, BoardStage

        stages_map = dict(
            BoardStage.objects.filter(tablero__organizacion_id=case.organizacion_id).values_list(
                "id", "nombre"
            )
        )
        boards_map = dict(
            Board.objects.filter(organizacion_id=case.organizacion_id).values_list("id", "nombre")
        )
        deps_map = dict(
            Department.objects.filter(organizacion_id=case.organizacion_id).values_list(
                "id", "nombre"
            )
        )
        users_map = {
            u.id: (u.nombre_completo or u.email)
            for u in User.objects.filter(organizacion_id=case.organizacion_id)
        }

        for idx, record in enumerate(history_list):
            autor_nombre = (
                (record.history_user.nombre_completo or record.history_user.email)
                if record.history_user_id
                else "Sistema"
            )
            if idx == 0:
                items.append(
                    {
                        "id": f"hist-{record.history_id}",
                        "categoria": "cambio",
                        "subtipo": "creacion",
                        "fecha": record.history_date,
                        "autor_id": record.history_user_id,
                        "autor_nombre": autor_nombre,
                        "titulo": f"Caso creado ({record.codigo})",
                        "descripcion": record.history_change_reason or "Registro inicial del caso.",
                        "detalle": {"cambios": []},
                    }
                )
                continue

            prev = history_list[idx - 1]
            delta = record.diff_against(prev)
            cambios = []
            for change in delta.changes:
                if change.field not in FIELD_LABELS:
                    continue
                cambios.append(
                    {
                        "campo": change.field,
                        "etiqueta": FIELD_LABELS[change.field],
                        "anterior": _resolve_fk_display(
                            change.field, change.old, stages_map, boards_map, deps_map, users_map
                        ),
                        "nuevo": _resolve_fk_display(
                            change.field, change.new, stages_map, boards_map, deps_map, users_map
                        ),
                    }
                )
            if not cambios and not record.history_change_reason:
                continue
            resumen_cambios = "; ".join(
                f"{c['etiqueta']}: {c['anterior']} → {c['nuevo']}" for c in cambios
            )
            items.append(
                {
                    "id": f"hist-{record.history_id}",
                    "categoria": "cambio",
                    "subtipo": "actualizacion",
                    "fecha": record.history_date,
                    "autor_id": record.history_user_id,
                    "autor_nombre": autor_nombre,
                    "titulo": record.history_change_reason or "Actualización de caso",
                    "descripcion": resumen_cambios or (record.history_change_reason or ""),
                    "detalle": {"cambios": cambios},
                }
            )

    items.sort(key=lambda x: x["fecha"], reverse=True)
    return items


def build_calendar_events(
    organizacion_id: int,
    *,
    desde_raw: str | None = None,
    hasta_raw: str | None = None,
    tablero_id: str | None = None,
    departamento_id: str | None = None,
    asignado_a_id: int | None = None,
) -> list[dict]:
    """Construye eventos para la vista Calendario combinando actividades y fechas límite de casos."""
    hoy = timezone.localdate()
    desde = parse_flexible_date(desde_raw) if desde_raw else hoy.replace(day=1)
    hasta = parse_flexible_date(hasta_raw) if hasta_raw else date(
        hoy.year + (1 if hoy.month == 12 else 0),
        (hoy.month % 12) + 1,
        28,
    )

    events: list[dict] = []

    act_qs = CaseActivity.objects.filter(
        organizacion_id=organizacion_id,
        fecha_vencimiento__gte=desde,
        fecha_vencimiento__lte=hasta,
    ).select_related("caso", "caso__etapa", "caso__tablero", "tipo", "asignado_a")

    if tablero_id:
        act_qs = act_qs.filter(caso__tablero_id=tablero_id)
    if departamento_id:
        act_qs = act_qs.filter(caso__departamento_id=departamento_id)
    if asignado_a_id:
        act_qs = act_qs.filter(asignado_a_id=asignado_a_id)

    for act in act_qs:
        events.append(
            {
                "id": f"act-{act.id}",
                "tipo_evento": "actividad",
                "caso_id": act.caso_id,
                "caso_codigo": act.caso.codigo,
                "caso_titulo": act.caso.titulo,
                "titulo": f"{act.tipo.nombre}: {act.resumen}",
                "fecha": act.fecha_vencimiento.isoformat(),
                "hora": act.hora_vencimiento.strftime("%H:%M") if act.hora_vencimiento else None,
                "estado": act.estado,
                "semaforo": act.semaforo,
                "color": act.tipo.color,
                "tablero_id": act.caso.tablero_id,
                "etapa_nombre": act.caso.etapa.nombre,
                "asignado_a_nombre": (
                    (act.asignado_a.nombre_completo or act.asignado_a.email)
                    if act.asignado_a_id
                    else None
                ),
            }
        )

    start_dt = timezone.make_aware(datetime.combine(desde, time.min))
    end_dt = timezone.make_aware(datetime.combine(hasta, time.max))
    case_qs = Case.objects.filter(
        organizacion_id=organizacion_id,
        fecha_limite__gte=start_dt,
        fecha_limite__lte=end_dt,
    ).select_related("tablero", "etapa", "asignado_a")

    if tablero_id:
        case_qs = case_qs.filter(tablero_id=tablero_id)
    if departamento_id:
        case_qs = case_qs.filter(departamento_id=departamento_id)
    if asignado_a_id:
        case_qs = case_qs.filter(asignado_a_id=asignado_a_id)

    for c in case_qs:
        local_dt = timezone.localtime(c.fecha_limite)
        fecha_d = local_dt.date()
        if c.cerrado_en:
            semaforo = "completada"
        elif fecha_d < hoy:
            semaforo = "vencida"
        elif fecha_d == hoy:
            semaforo = "hoy"
        else:
            semaforo = "futura"
        events.append(
            {
                "id": f"caso-{c.id}",
                "tipo_evento": "caso_limite",
                "caso_id": c.id,
                "caso_codigo": c.codigo,
                "caso_titulo": c.titulo,
                "titulo": f"[{c.codigo}] {c.titulo}",
                "fecha": fecha_d.isoformat(),
                "hora": local_dt.strftime("%H:%M"),
                "estado": "cerrado" if c.cerrado_en else "abierto",
                "semaforo": semaforo,
                "color": c.etapa.color,
                "tablero_id": c.tablero_id,
                "etapa_nombre": c.etapa.nombre,
                "asignado_a_nombre": (
                    (c.asignado_a.nombre_completo or c.asignado_a.email)
                    if c.asignado_a_id
                    else None
                ),
            }
        )

    events.sort(key=lambda e: (e["fecha"], e["hora"] or "99:99"))
    return events
