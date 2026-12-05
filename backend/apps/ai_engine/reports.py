"""Reportes semanales de IA por canal: resumen, temas (agrupación por embeddings) y sentimiento."""

import logging
import re
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from apps.channels.models import Channel
from apps.core.models import Organization
from apps.core.tenancy import org_context
from apps.inbox.models import Message

from .adapters import AIError, mock_embedding
from .models import AIReport
from .services import _coseno, chat, embeddings

logger = logging.getLogger(__name__)

FUNCION = "resumen"
# Léxico de sentimiento negativo (raíces, sin tildes). Evita gastar IA por cada mensaje.
_NEGATIVAS = re.compile(
    r"\b(mal[oa]?s?|pesim[oa]s?|terribl\w*|queja\w*|reclam\w*|molest\w*|enoj\w*|"
    r"in[uú]til\w*|nunca|demora\w*|tard[oó]|lento|engan\w*|estafa\w*|p[eé]sim\w*|"
    r"decepcion\w*|inaceptable|harto|cansad[oa]|no funciona|sin respuesta)\b",
    re.IGNORECASE,
)


def es_negativo(texto: str) -> bool:
    return bool(_NEGATIVAS.search(texto or ""))


def semana_anterior(hoy=None):
    """Lunes–domingo de la semana ya cerrada."""
    hoy = hoy or timezone.localdate()
    fin = hoy - timedelta(days=hoy.weekday() + 1)
    return fin - timedelta(days=6), fin


def agrupar_temas(textos, vectores, umbral, max_temas):
    """Agrupación voraz por similitud coseno; devuelve los grupos más grandes."""
    grupos: list[dict] = []
    for t, v in zip(textos, vectores, strict=True):
        mejor = max(grupos, key=lambda g: _coseno(g["centro"], v), default=None)
        if mejor and _coseno(mejor["centro"], v) >= umbral:
            n = len(mejor["textos"])
            mejor["centro"] = [(c * n + x) / (n + 1) for c, x in zip(mejor["centro"], v, strict=True)]
            mejor["textos"].append(t)
        else:
            grupos.append({"centro": list(v), "textos": [t]})
    grupos.sort(key=lambda g: -len(g["textos"]))
    return [
        {"tema": g["textos"][0][:80], "mensajes": len(g["textos"]),
         "ejemplos": [x[:160] for x in g["textos"][:3]]}
        for g in grupos[:max_temas]
    ]


def generar_reporte(canal: Channel, desde, hasta) -> AIReport:
    """Genera (o regenera) el reporte del canal; idempotente por (canal, desde, hasta)."""
    org = canal.organizacion
    textos = list(
        Message.objects.filter(
            organizacion=org, conversacion__canal=canal,
            direccion=Message.Direccion.ENTRANTE, tipo=Message.TipoMensaje.TEXT,
            creado_en__date__gte=desde, creado_en__date__lte=hasta,
        ).exclude(contenido="").values_list("contenido", flat=True)[: settings.AI_REPORT_MAX_MESSAGES]
    )
    datos = {"estado": AIReport.Estado.SIN_DATOS, "resumen": "", "temas": [], "total_mensajes": 0,
             "mensajes_negativos": 0, "porcentaje_negativo": 0, "alerta_sentimiento": False,
             "es_mock": False, "costo_usd": Decimal("0"), "error": ""}
    if textos:
        negativos = sum(es_negativo(t) for t in textos)
        pct = round(100 * negativos / len(textos), 1)
        costo, mock = Decimal("0"), False
        try:  # embeddings reales si hay ruta; si no, el vectorizador local (sin gasto)
            out = embeddings(org, textos)
            vecs, costo, mock = out.resultado.vectores, costo + out.costo_usd, out.resultado.mock
        except AIError:
            vecs, mock = [mock_embedding(t) for t in textos], True
        datos.update(
            estado=AIReport.Estado.OK, total_mensajes=len(textos), mensajes_negativos=negativos,
            porcentaje_negativo=pct, es_mock=mock,
            alerta_sentimiento=pct >= settings.AI_REPORT_NEGATIVE_ALERT_PCT
            and negativos >= settings.AI_REPORT_NEGATIVE_MIN,
            temas=agrupar_temas(textos, vecs, settings.AI_REPORT_TOPIC_SIMILARITY,
                                settings.AI_REPORT_MAX_TOPICS),
        )
        try:
            muestra = "\n".join(f"- {t[:200]}" for t in textos[:60])
            out = chat(
                org, FUNCION,
                [{"role": "user", "content": "Resume en español, en 3 frases, los motivos de "
                  f"contacto de estos mensajes de ciudadanos:\n{muestra}"}],
                clave=f"reporte-{canal.id}",
            )
            datos.update(resumen=out.resultado.texto, es_mock=mock or out.resultado.mock,
                         costo_usd=costo + out.costo_usd)
        except AIError as exc:  # sin ruta, tope de gasto o proveedor caído
            datos.update(estado=AIReport.Estado.PARCIAL, error=str(exc)[:300], costo_usd=costo)
    reporte, _ = AIReport.objects.update_or_create(
        canal=canal, desde=desde, hasta=hasta, defaults={"organizacion": org, **datos}
    )
    return reporte


def generar_semanal(hoy=None) -> int:
    desde, hasta = semana_anterior(hoy)
    n = 0
    canales = (
        Channel.objects.unscoped()
        .filter(activo=True, organizacion__estado=Organization.Estado.ACTIVA)
        .select_related("organizacion")
    )
    for canal in canales:
        try:
            with org_context(canal.organizacion):
                generar_reporte(canal, desde, hasta)
            n += 1
        except Exception:  # noqa: BLE001 - un canal no debe frenar a los demás
            logger.exception("Reporte de IA falló para el canal %s", canal.id)
    return n
