"""Exportación de datos de una organización (contactos, conversaciones, mensajes) a ZIP de CSV."""

import csv
import io
import json
import tempfile
import zipfile

from django.db import models
from django.utils import timezone

from apps.core.models import Organization
from apps.core.tenancy import org_context

FORMULA_PREFIJOS = ("=", "+", "-", "@", "\t", "\r")


def _celda(valor) -> str:
    """Convierte a texto: fechas `dd/mm/yyyy HH:mm`, JSON serializado y neutraliza fórmulas de Excel."""
    if valor is None:
        return ""
    if hasattr(valor, "strftime"):
        if hasattr(valor, "hour") and timezone.is_aware(valor):
            valor = timezone.localtime(valor)
        return valor.strftime("%d/%m/%Y %H:%M" if hasattr(valor, "hour") else "%d/%m/%Y")
    if isinstance(valor, (dict, list)):
        valor = json.dumps(valor, ensure_ascii=False)
    texto = str(valor)
    return "'" + texto if texto.startswith(FORMULA_PREFIJOS) else texto


def _campos(modelo) -> list[models.Field]:
    return [
        f
        for f in modelo._meta.concrete_fields
        if f.name != "organizacion" and not isinstance(f, models.FileField)
    ]


def _escribir_csv(zf: zipfile.ZipFile, nombre: str, modelo, org: Organization) -> int:
    campos = _campos(modelo)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([f.attname for f in campos])
    total = 0
    with zf.open(nombre, "w") as destino:
        destino.write(b"\xef\xbb\xbf")  # BOM: Excel abre el UTF-8 correctamente
        for obj in modelo.objects.filter(organizacion=org).order_by("pk").iterator(chunk_size=1000):
            writer.writerow([_celda(getattr(obj, f.attname)) for f in campos])
            total += 1
            if buffer.tell() > 1 << 20:
                destino.write(buffer.getvalue().encode("utf-8"))
                buffer.seek(0)
                buffer.truncate()
        destino.write(buffer.getvalue().encode("utf-8"))
    return total


def exportar_organizacion_zip(org: Organization):
    """Devuelve un archivo temporal (posicionado al inicio) con `contactos.csv`, `conversaciones.csv`, `mensajes.csv`."""
    from apps.contacts.models import Contact
    from apps.inbox.models import Conversation, Message

    archivo = tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024)
    with org_context(org.id), zipfile.ZipFile(archivo, "w", zipfile.ZIP_DEFLATED) as zf:
        for nombre, modelo in (
            ("contactos.csv", Contact),
            ("conversaciones.csv", Conversation),
            ("mensajes.csv", Message),
        ):
            _escribir_csv(zf, nombre, modelo, org)
    archivo.seek(0)
    return archivo
