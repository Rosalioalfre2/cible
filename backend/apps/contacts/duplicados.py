"""Detección de contactos duplicados, fusión auditable y línea de tiempo unificada entre canales."""

import re

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.contacts.habeas_services import fetch_contact_conversations
from apps.contacts.models import Contact, HabeasDataRecord

# Campos de texto que se completan desde los duplicados cuando el principal los tiene vacíos.
CAMPOS_TEXTO = [
    "apellido", "correo", "telefono", "whatsapp_id", "instagram_handle", "facebook_psid",
    "cargo", "ciudad", "pais",
]


def clave_telefono(valor: str) -> str:
    """Solo dígitos; con 10+ dígitos compara los últimos 10 (ignora prefijo de país)."""
    # shortcut: dos países con los mismos últimos 10 dígitos chocarían; improbable a esta escala.
    digitos = re.sub(r"\D", "", valor or "")
    return digitos[-10:] if len(digitos) >= 10 else digitos if len(digitos) >= 7 else ""


def _claves(c: Contact) -> set[str]:
    claves = {f"t:{clave_telefono(c.telefono)}", f"t:{clave_telefono(c.whatsapp_id)}"}
    if c.correo:
        claves.add(f"e:{c.correo.strip().lower()}")
    return {k for k in claves if k not in ("t:", "e:")}


def detectar_duplicados(org_id: int) -> list[dict]:
    """Grupos de contactos activos que comparten teléfono normalizado o correo."""
    contactos = list(
        Contact.objects.filter(organizacion_id=org_id, activo=True).order_by("id")
    )
    padre = {c.id: c.id for c in contactos}

    def raiz(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    vistos: dict[str, int] = {}
    motivos: dict[int, set[str]] = {}
    for c in contactos:
        for k in _claves(c):
            if k in vistos:
                padre[raiz(c.id)] = raiz(vistos[k])
                motivos.setdefault(c.id, set()).add("telefono" if k[0] == "t" else "correo")
                motivos.setdefault(vistos[k], set()).add("telefono" if k[0] == "t" else "correo")
            else:
                vistos[k] = c.id
    grupos: dict[int, list[Contact]] = {}
    for c in contactos:
        grupos.setdefault(raiz(c.id), []).append(c)
    return [
        {"coincide_por": sorted(set().union(*(motivos.get(c.id, set()) for c in g))), "contactos": g}
        for g in grupos.values() if len(g) > 1
    ]


def _repuntar_unico(qs, campo_unico: str, principal: Contact):
    """Mueve filas al principal; si ya existe la pareja (único), elimina la del duplicado."""
    existentes = set(
        qs.model._base_manager.filter(contacto=principal).values_list(campo_unico, flat=True)
    )
    for fila in qs:
        if getattr(fila, campo_unico) in existentes:
            fila.delete()
        else:
            fila.contacto = principal
            fila.save(update_fields=["contacto"])
            existentes.add(getattr(fila, campo_unico))


def fusionar_contactos(principal: Contact, duplicados: list[Contact], usuario) -> Contact:
    """Fusiona `duplicados` en `principal`; los duplicados quedan archivados (no se borran)."""
    org_id = principal.organizacion_id
    ids = {d.id for d in duplicados}
    if not ids or principal.id in ids:
        raise ValidationError({"duplicados": "Elige al menos un contacto distinto del principal."})
    if any(d.organizacion_id != org_id for d in duplicados):
        raise ValidationError({"duplicados": "Los contactos deben pertenecer a la misma organización."})

    with transaction.atomic():
        estado_previo = principal.habeas_data_estado
        for d in duplicados:
            for campo in CAMPOS_TEXTO:
                if not getattr(principal, campo) and getattr(d, campo):
                    setattr(principal, campo, getattr(d, campo))
            if not principal.organizacion_aliada_id:
                principal.organizacion_aliada_id = d.organizacion_aliada_id
            if not principal.propietario_id:
                principal.propietario_id = d.propietario_id
            principal.campos_dinamicos = {**d.campos_dinamicos, **principal.campos_dinamicos}
            if d.notas:
                principal.notas = f"{principal.notas}\n[Fusionado de #{d.id}] {d.notas}".strip()
            principal.etiquetas.add(*d.etiquetas.all())
            # Consentimiento: la baja (opt-out) siempre prevalece; luego opt-in sobre pendiente.
            peso = {"opt_out": 2, "opt_in": 1, "pendiente": 0}
            if peso[d.habeas_data_estado] > peso[principal.habeas_data_estado]:
                principal.habeas_data_estado = d.habeas_data_estado
                principal.habeas_data_fecha = d.habeas_data_fecha
                principal.habeas_data_canal = d.habeas_data_canal
                principal.habeas_data_nota = d.habeas_data_nota

            d.casos.update(contacto=principal)
            d.historial_habeas_data.update(contacto=principal)
            d.solicitudes_habeas_data.update(contacto=principal)
            d.resumenes_ia.update(contacto=principal)
            _repuntar_unico(d.envios_campana.all(), "campana_id", principal)
            _repuntar_unico(d.secuencias.all(), "secuencia_id", principal)
            from apps.inbox.models import Conversation

            Conversation.objects.filter(
                organizacion_id=org_id, contacto_id_ref=d.id
            ).update(contacto_id_ref=principal.id)

            d.activo = False
            d.notas = f"{d.notas}\nFusionado en el contacto #{principal.id} el {timezone.localdate():%d/%m/%Y}.".strip()
            d.save(update_fields=["activo", "notas", "actualizado_en"])

        principal.save()
        if principal.habeas_data_estado != estado_previo:
            HabeasDataRecord.objects.create(
                organizacion_id=org_id, contacto=principal, estado=principal.habeas_data_estado,
                canal="fusion", fuente=f"Fusión de contactos {sorted(ids)}",
                evidencia="Estado heredado de un contacto duplicado fusionado.",
                registrado_por=usuario,
            )
    return principal


def linea_de_tiempo(contact: Contact, limite: int = 200) -> list[dict]:
    """Mensajes y notas de todas las conversaciones del contacto, de todos los canales, más recientes primero."""
    eventos = []
    for conv in fetch_contact_conversations(contact):
        base = {"conversacion_id": conv["id"], "canal": conv["canal"], "canal_tipo": conv["canal_tipo"],
                "asunto": conv["asunto"]}
        eventos += [
            {**base, "tipo": "mensaje", "direccion": m["direccion"], "contenido": m["contenido"],
             "autor": m["autor"], "es_bot": m["es_bot"], "fecha": m["creado_en"]}
            for m in conv["mensajes"]
        ]
        eventos += [
            {**base, "tipo": "nota", "direccion": "interna", "contenido": n["contenido"],
             "autor": n["autor"], "es_bot": False, "fecha": n["creado_en"]}
            for n in conv["notas_internas"]
        ]
    eventos.sort(key=lambda e: e["fecha"] or "", reverse=True)
    return eventos[:limite]
