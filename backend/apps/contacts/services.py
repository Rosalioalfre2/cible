import csv
from io import BytesIO, StringIO

from django.db import transaction
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from rest_framework import serializers

from apps.contacts.models import (
    AlliedOrganization,
    Contact,
    ContactTag,
    CustomFieldDefinition,
    HabeasDataRecord,
)
from apps.contacts.validators import parse_flexible_date, validate_custom_fields
from apps.core.audit import obtener_ip_cliente

BASE_EXPORT_COLUMNS = [
    ("nombre", "Nombre"),
    ("apellido", "Apellido"),
    ("correo", "Correo"),
    ("telefono", "Teléfono"),
    ("whatsapp_id", "WhatsApp ID"),
    ("instagram_handle", "Instagram"),
    ("facebook_psid", "Messenger PSID"),
    ("organizacion_aliada", "Organización Aliada"),
    ("cargo", "Cargo"),
    ("ciudad", "Ciudad"),
    ("pais", "País"),
    ("canal_origen", "Canal de Origen"),
    ("etiquetas", "Etiquetas"),
    ("habeas_data_estado", "Habeas Data"),
    ("habeas_data_fecha", "Fecha Habeas Data"),
    ("notas", "Notas"),
    ("creado_en", "Creado En"),
]

TEMPLATE_BASE_COLUMNS = [
    ("nombre", "nombre"),
    ("apellido", "apellido"),
    ("correo", "correo"),
    ("telefono", "telefono"),
    ("whatsapp_id", "whatsapp_id"),
    ("instagram_handle", "instagram_handle"),
    ("facebook_psid", "facebook_psid"),
    ("organizacion_aliada", "organizacion_aliada"),
    ("cargo", "cargo"),
    ("ciudad", "ciudad"),
    ("pais", "pais"),
    ("canal_origen", "canal_origen"),
    ("etiquetas", "etiquetas"),
    ("habeas_data_estado", "habeas_data_estado"),
    ("notas", "notas"),
]

HEADER_ALIASES = {
    "nombre": "nombre",
    "first_name": "nombre",
    "apellido": "apellido",
    "last_name": "apellido",
    "correo": "correo",
    "email": "correo",
    "correo_electronico": "correo",
    "telefono": "telefono",
    "teléfono": "telefono",
    "phone": "telefono",
    "whatsapp_id": "whatsapp_id",
    "whatsapp": "whatsapp_id",
    "instagram": "instagram_handle",
    "instagram_handle": "instagram_handle",
    "messenger_psid": "facebook_psid",
    "facebook_psid": "facebook_psid",
    "organizacion_aliada": "organizacion_aliada",
    "organización_aliada": "organizacion_aliada",
    "organizacion": "organizacion_aliada",
    "cargo": "cargo",
    "ciudad": "ciudad",
    "pais": "pais",
    "país": "pais",
    "canal_origen": "canal_origen",
    "canal_de_origen": "canal_origen",
    "etiquetas": "etiquetas",
    "tags": "etiquetas",
    "habeas_data": "habeas_data_estado",
    "habeas_data_estado": "habeas_data_estado",
    "notas": "notas",
}


def format_dt_ddmmyyyy(dt) -> str:
    if not dt:
        return ""
    local_dt = timezone.localtime(dt) if timezone.is_aware(dt) else dt
    return local_dt.strftime("%d/%m/%Y %H:%M")


def format_date_ddmmyyyy(val) -> str:
    if not val:
        return ""
    try:
        return parse_flexible_date(val).strftime("%d/%m/%Y")
    except ValueError:
        return str(val)


def _get_contact_dynamic_fields(organizacion_id: int) -> list[CustomFieldDefinition]:
    return list(
        CustomFieldDefinition.objects.filter(
            organizacion_id=organizacion_id,
            entidad=CustomFieldDefinition.Entidad.CONTACTO,
            activo=True,
        ).order_by("orden", "id")
    )


def _build_workbook(headers: list[str], rows: list[list], sheet_title: str = "Contactos") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title

    header_fill = PatternFill(start_color="0D9488", end_color="0D9488", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for row in rows:
        ws.append(row)

    for col_idx, header in enumerate(headers, start=1):
        max_len = len(str(header))
        for row in rows[:200]:
            val = row[col_idx - 1] if col_idx - 1 < len(row) else ""
            max_len = max(max_len, len(str(val or "")))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 42)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_csv(headers: list[str], rows: list[list]) -> bytes:
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def export_contacts(queryset, organizacion_id: int, formato: str = "xlsx") -> tuple[bytes, str, str]:
    """Exporta contactos en Excel (.xlsx) o CSV con fechas dd/mm/yyyy y campos dinámicos."""
    dynamic_defs = _get_contact_dynamic_fields(organizacion_id)
    headers = [label for _, label in BASE_EXPORT_COLUMNS] + [d.etiqueta for d in dynamic_defs]

    rows: list[list] = []
    for contact in queryset.select_related("organizacion_aliada").prefetch_related("etiquetas"):
        tags_str = ", ".join(t.nombre for t in contact.etiquetas.all())
        base_row = [
            contact.nombre,
            contact.apellido,
            contact.correo,
            contact.telefono,
            contact.whatsapp_id,
            contact.instagram_handle,
            contact.facebook_psid,
            contact.organizacion_aliada.nombre if contact.organizacion_aliada_id else "",
            contact.cargo,
            contact.ciudad,
            contact.pais,
            contact.canal_origen,
            tags_str,
            contact.habeas_data_estado,
            format_dt_ddmmyyyy(contact.habeas_data_fecha),
            contact.notas,
            format_dt_ddmmyyyy(contact.creado_en),
        ]
        dyn_values = contact.campos_dinamicos or {}
        for d in dynamic_defs:
            val = dyn_values.get(d.clave, "")
            if d.tipo == CustomFieldDefinition.TipoDato.FECHA and val:
                val = format_date_ddmmyyyy(val)
            elif d.tipo == CustomFieldDefinition.TipoDato.BOOLEANO and isinstance(val, bool):
                val = "Sí" if val else "No"
            base_row.append("" if val is None else val)
        rows.append(base_row)

    fmt = (formato or "xlsx").lower().strip()
    if fmt == "csv":
        return (
            _build_csv(headers, rows),
            "text/csv; charset=utf-8",
            "contactos.csv",
        )
    return (
        _build_workbook(headers, rows, sheet_title="Contactos"),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "contactos.xlsx",
    )


def export_import_template(organizacion_id: int, formato: str = "xlsx") -> tuple[bytes, str, str]:
    dynamic_defs = _get_contact_dynamic_fields(organizacion_id)
    headers = [col for col, _ in TEMPLATE_BASE_COLUMNS] + [d.clave for d in dynamic_defs]
    sample_row = [
        "María",
        "López",
        "maria.lopez@ejemplo.org",
        "+503 7000 0000",
        "50370000000",
        "@marialopez",
        "",
        "Fundación Esperanza",
        "Coordinadora",
        "San Salvador",
        "El Salvador",
        "importacion",
        "voluntariado, aliada",
        "opt_in",
        "Contacto de ejemplo",
    ] + ["" for _ in dynamic_defs]

    fmt = (formato or "xlsx").lower().strip()
    if fmt == "csv":
        return (
            _build_csv(headers, [sample_row]),
            "text/csv; charset=utf-8",
            "plantilla_contactos.csv",
        )
    return (
        _build_workbook(headers, [sample_row], sheet_title="Plantilla"),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "plantilla_contactos.xlsx",
    )


def _normalize_header(raw_header: str) -> str:
    return (
        str(raw_header or "")
        .strip()
        .lower()
        .replace(" ", "_")
        .replace("-", "_")
    )


def _read_uploaded_rows(file_obj) -> tuple[list[str], list[dict]]:
    filename = (getattr(file_obj, "name", "") or "").lower()
    raw_bytes = file_obj.read()

    if filename.endswith(".xlsx") or filename.endswith(".xlsm"):
        wb = load_workbook(BytesIO(raw_bytes), read_only=True, data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        if not all_rows:
            return [], []
        headers = [str(h or "").strip() for h in all_rows[0]]
        records = []
        for row_vals in all_rows[1:]:
            if not any(v is not None and str(v).strip() != "" for v in row_vals):
                continue
            record = {
                headers[idx]: (row_vals[idx] if idx < len(row_vals) else "")
                for idx in range(len(headers))
                if headers[idx]
            }
            records.append(record)
        return headers, records

    # Default: CSV
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(StringIO(text), delimiter=delimiter)
    headers = list(reader.fieldnames or [])
    records = [
        {k: v for k, v in row.items() if k}
        for row in reader
        if any(v is not None and str(v).strip() != "" for v in row.values())
    ]
    return headers, records


def import_contacts_file(
    file_obj,
    *,
    organizacion,
    usuario,
    request=None,
    actualizar_existentes: bool = True,
) -> dict:
    """Importa contactos desde CSV o Excel (.xlsx) validando campos dinámicos y Habeas Data."""
    headers, raw_rows = _read_uploaded_rows(file_obj)
    if not headers or not raw_rows:
        raise serializers.ValidationError(
            {"archivo": ["El archivo está vacío o no tiene encabezados válidos."]}
        )

    dynamic_defs = _get_contact_dynamic_fields(organizacion.id)
    dyn_by_alias: dict[str, CustomFieldDefinition] = {}
    for d in dynamic_defs:
        dyn_by_alias[_normalize_header(d.clave)] = d
        dyn_by_alias[_normalize_header(d.etiqueta)] = d

    valid_hd = {c for c, _ in Contact.HabeasDataEstado.choices}
    creados = 0
    actualizados = 0
    omitidos = 0
    errores: list[dict] = []

    for idx, raw_row in enumerate(raw_rows, start=2):
        mapped: dict[str, str] = {}
        dyn_incoming: dict = {}

        for raw_key, raw_val in raw_row.items():
            norm_key = _normalize_header(raw_key)
            val = "" if raw_val is None else str(raw_val).strip()
            if norm_key in HEADER_ALIASES:
                mapped[HEADER_ALIASES[norm_key]] = val
            elif norm_key in dyn_by_alias:
                if val != "":
                    dyn_incoming[dyn_by_alias[norm_key].clave] = raw_val

        nombre = mapped.get("nombre", "").strip()
        if not nombre:
            errores.append({"fila": idx, "detalle": "El campo 'nombre' es obligatorio."})
            continue

        correo = mapped.get("correo", "").strip().lower()
        telefono = mapped.get("telefono", "").strip()
        whatsapp_id = mapped.get("whatsapp_id", "").strip()

        hd_estado = mapped.get("habeas_data_estado", "").strip().lower()
        if hd_estado and hd_estado not in valid_hd:
            errores.append(
                {
                    "fila": idx,
                    "detalle": f"Estado Habeas Data inválido '{hd_estado}'. Usa: pendiente, opt_in u opt_out.",
                }
            )
            continue

        existing_contact = None
        if correo:
            existing_contact = Contact.objects.filter(
                organizacion=organizacion, correo=correo
            ).first()
        if not existing_contact and telefono:
            existing_contact = Contact.objects.filter(
                organizacion=organizacion, telefono=telefono
            ).first()
        if not existing_contact and whatsapp_id:
            existing_contact = Contact.objects.filter(
                organizacion=organizacion, whatsapp_id=whatsapp_id
            ).first()

        if existing_contact and not actualizar_existentes:
            omitidos += 1
            continue

        try:
            validated_dyn = validate_custom_fields(
                organizacion.id,
                CustomFieldDefinition.Entidad.CONTACTO,
                dyn_incoming,
                existing=existing_contact.campos_dinamicos if existing_contact else {},
                partial=bool(existing_contact),
            )
        except serializers.ValidationError as exc:
            errores.append({"fila": idx, "detalle": str(exc.detail)})
            continue

        with transaction.atomic():
            allied_org = None
            allied_name = mapped.get("organizacion_aliada", "").strip()
            if allied_name:
                allied_org, _ = AlliedOrganization.objects.get_or_create(
                    organizacion=organizacion,
                    nombre=allied_name,
                )

            defaults = {
                "nombre": nombre,
                "apellido": mapped.get("apellido", ""),
                "correo": correo,
                "telefono": telefono,
                "whatsapp_id": whatsapp_id,
                "instagram_handle": mapped.get("instagram_handle", ""),
                "facebook_psid": mapped.get("facebook_psid", ""),
                "cargo": mapped.get("cargo", ""),
                "ciudad": mapped.get("ciudad", ""),
                "pais": mapped.get("pais", ""),
                "canal_origen": mapped.get("canal_origen", "") or "importacion",
                "notas": mapped.get("notas", ""),
                "campos_dinamicos": validated_dyn,
                "activo": True,
            }
            if allied_org:
                defaults["organizacion_aliada"] = allied_org

            if existing_contact:
                prev_hd = existing_contact.habeas_data_estado
                for k, v in defaults.items():
                    if v != "" or k in {"campos_dinamicos", "activo"}:
                        setattr(existing_contact, k, v)
                if hd_estado and hd_estado != prev_hd:
                    existing_contact.habeas_data_estado = hd_estado
                    existing_contact.habeas_data_fecha = timezone.now()
                    existing_contact.habeas_data_canal = "importacion"
                existing_contact.save()
                contact = existing_contact
                actualizados += 1
                if hd_estado and hd_estado != prev_hd:
                    HabeasDataRecord.objects.create(
                        organizacion=organizacion,
                        contacto=contact,
                        estado=hd_estado,
                        canal="importacion",
                        fuente=getattr(file_obj, "name", "importacion"),
                        evidencia="Actualizado durante importación masiva",
                        registrado_por=usuario,
                        ip=obtener_ip_cliente(request),
                    )
            else:
                if hd_estado:
                    defaults["habeas_data_estado"] = hd_estado
                    defaults["habeas_data_fecha"] = timezone.now()
                    defaults["habeas_data_canal"] = "importacion"
                contact = Contact.objects.create(
                    organizacion=organizacion,
                    propietario=usuario,
                    **defaults,
                )
                creados += 1
                if hd_estado:
                    HabeasDataRecord.objects.create(
                        organizacion=organizacion,
                        contacto=contact,
                        estado=hd_estado,
                        canal="importacion",
                        fuente=getattr(file_obj, "name", "importacion"),
                        evidencia="Registrado durante importación masiva",
                        registrado_por=usuario,
                        ip=obtener_ip_cliente(request),
                    )

            tags_raw = mapped.get("etiquetas", "")
            if tags_raw:
                tag_objs = []
                for tag_name in [t.strip() for t in tags_raw.split(",") if t.strip()]:
                    tag_obj, _ = ContactTag.objects.get_or_create(
                        organizacion=organizacion,
                        nombre=tag_name[:60],
                    )
                    tag_objs.append(tag_obj)
                if tag_objs:
                    contact.etiquetas.add(*tag_objs)

    return {
        "creados": creados,
        "actualizados": actualizados,
        "omitidos": omitidos,
        "errores": errores,
    }


def etiquetar_contacto(
    contacto_id: int | None,
    etiqueta: str,
    *,
    organizacion_id: int | None = None,
) -> None:
    """Asigna la etiqueta al contacto (la crea si no existe). Valida pertenencia a organización."""
    nombre = (etiqueta or "").strip()[:60]
    if not (contacto_id and nombre):
        return
    qs = Contact.objects.select_related("organizacion").filter(pk=contacto_id)
    if organizacion_id is not None:
        qs = qs.filter(organizacion_id=organizacion_id)
    contact = qs.first()
    if not contact or not contact.organizacion.activo:
        return
    tag, _ = ContactTag.objects.get_or_create(organizacion_id=contact.organizacion_id, nombre=nombre)
    contact.etiquetas.add(tag)
