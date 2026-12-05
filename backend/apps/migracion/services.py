"""Importador Aumenta2 AI -> contacts / crm / inbox. Idempotente, con dry-run."""
from django.db import transaction

from apps.contacts.services import _normalize_header, _read_uploaded_rows, import_contacts_file
from apps.crm.models import Board, BoardStage
from apps.inbox.models import ACDRule, QuickReply

_SI = {"1", "si", "sí", "true", "x", "yes"}


def _val(row: dict, *claves) -> str:
    norm = {_normalize_header(k): ("" if v is None else str(v).strip()) for k, v in row.items()}
    for c in claves:
        if norm.get(c):
            return norm[c]
    return ""


def _importar_embudos(file_obj, org) -> dict:
    """Columnas: embudo, etapa, orden, tipo_cierre (ganado|perdido)."""
    res = {"tableros_creados": 0, "etapas_creadas": 0, "etapas_actualizadas": 0, "errores": []}
    _, rows = _read_uploaded_rows(file_obj)
    for i, row in enumerate(rows, start=2):
        embudo, etapa = _val(row, "embudo", "tablero"), _val(row, "etapa")
        if not embudo or not etapa:
            res["errores"].append({"fila": i, "error": "Faltan embudo o etapa."})
            continue
        try:
            orden = int(_val(row, "orden") or 0)
        except ValueError:
            res["errores"].append({"fila": i, "error": "Orden no numérico."})
            continue
        board, nuevo = Board.objects.get_or_create(organizacion=org, nombre=embudo)
        res["tableros_creados"] += nuevo
        cierre = _val(row, "tipo_cierre", "cierre").lower()
        _, creada = BoardStage.objects.update_or_create(
            tablero=board,
            nombre=etapa,
            defaults={
                "orden": orden,
                "es_cierre_exitoso": cierre in ("ganado", "exitoso"),
                "es_cierre_descartado": cierre in ("perdido", "descartado"),
            },
        )
        res["etapas_creadas"] += creada
        res["etapas_actualizadas"] += not creada
    # Cada tablero necesita una etapa inicial: la de menor orden.
    for board in Board.objects.filter(organizacion=org, etapas__isnull=False).distinct():
        if not board.etapas.filter(es_inicial=True).exists():
            primera = board.etapas.order_by("orden", "id").first()
            primera.es_inicial = True
            primera.save(update_fields=["es_inicial"])
    return res


def _importar_reglas(file_obj, org) -> dict:
    """Columnas: tipo (respuesta_rapida|acd), nombre, contenido, estrategia, max_conversaciones."""
    res = {"creadas": 0, "actualizadas": 0, "errores": []}
    _, rows = _read_uploaded_rows(file_obj)
    estrategias = {c for c, _ in ACDRule.Estrategia.choices}
    for i, row in enumerate(rows, start=2):
        tipo, nombre = _val(row, "tipo").lower(), _val(row, "nombre", "atajo")
        if not nombre:
            res["errores"].append({"fila": i, "error": "Falta nombre."})
            continue
        if tipo == "respuesta_rapida":
            contenido = _val(row, "contenido", "mensaje")
            if not contenido:
                res["errores"].append({"fila": i, "error": "Falta contenido."})
                continue
            atajo = nombre.strip().lstrip("/").lower()
            _, creada = QuickReply.objects.update_or_create(
                organizacion=org, atajo=atajo, defaults={"titulo": nombre[:120], "contenido": contenido}
            )
        elif tipo == "acd":
            est = _val(row, "estrategia") or ACDRule.Estrategia.MENOS_CARGA
            if est not in estrategias:
                res["errores"].append({"fila": i, "error": f"Estrategia desconocida: {est}."})
                continue
            _, creada = ACDRule.objects.update_or_create(
                organizacion=org,
                nombre=nombre,
                defaults={
                    "estrategia": est,
                    "max_conversaciones_por_asesor": int(_val(row, "max_conversaciones") or 15),
                },
            )
        else:
            res["errores"].append({"fila": i, "error": f"Tipo desconocido: {tipo or '(vacío)'}."})
            continue
        res["creadas"] += creada
        res["actualizadas"] += not creada
    return res


def importar_aumenta2(*, organizacion, usuario, contactos=None, embudos=None, reglas=None,
                      dry_run: bool = True, request=None) -> dict:
    """Importa los archivos dados. Con dry_run revierte todo y solo informa."""
    informe: dict = {"dry_run": dry_run}
    with transaction.atomic():
        if contactos:
            informe["contactos"] = import_contacts_file(
                contactos, organizacion=organizacion, usuario=usuario, request=request
            )
        if embudos:
            informe["embudos"] = _importar_embudos(embudos, organizacion)
        if reglas:
            informe["reglas"] = _importar_reglas(reglas, organizacion)
        if dry_run:
            transaction.set_rollback(True)
    return informe
