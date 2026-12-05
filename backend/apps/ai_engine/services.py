"""Orquestación de IA: rutas, fallback, topes de gasto, freno anti-bucle y registro de uso."""

import logging
import re
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import connection
from django.db.models import Sum
from django.utils import timezone
from pgvector.django import CosineDistance

from .adapters import AIError, AIProviderAdapter, AIResult
from .models import (
    AIPrompt,
    AITaskRoute,
    AIUsageLog,
    KnowledgeChunk,
    KnowledgeDocument,
)

logger = logging.getLogger(__name__)

UMBRAL_ALERTA = Decimal("0.8")


class AILimitExceeded(AIError):
    pass


class AILoopBrake(AIError):
    pass


@dataclass
class AIOutcome:
    resultado: AIResult
    proveedor: object
    modelo: str
    costo_usd: Decimal
    fallback_usado: bool


# ---------- consumo ----------
def _gasto(proveedor, desde) -> Decimal:
    total = AIUsageLog.objects.filter(proveedor=proveedor, creado_en__gte=desde).aggregate(
        t=Sum("costo_usd")
    )["t"]
    return total or Decimal("0")


def _inicios():
    ahora = timezone.localtime()
    dia = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    return dia, dia.replace(day=1)


def estado_consumo(proveedor) -> dict:
    dia, mes = _inicios()
    out = {"proveedor_id": proveedor.id, "proveedor": proveedor.nombre, "alerta_80": False,
           "bloqueado": False}
    for clave, desde, tope in (
        ("diario", dia, proveedor.tope_diario_usd),
        ("mensual", mes, proveedor.tope_mensual_usd),
    ):
        gasto = _gasto(proveedor, desde)
        pct = float(gasto / tope * 100) if tope else None
        out[clave] = {"gasto_usd": str(gasto), "tope_usd": str(tope) if tope else None,
                      "porcentaje": round(pct, 1) if pct is not None else None}
        if tope:
            out["alerta_80"] |= gasto >= tope * UMBRAL_ALERTA
            out["bloqueado"] |= gasto >= tope
    return out


def _freno_bucle(org, funcion, clave):
    limite = getattr(settings, "AI_LOOP_LIMIT", 20)
    ventana = getattr(settings, "AI_LOOP_WINDOW_SECONDS", 60)
    n = AIUsageLog.objects.filter(
        organizacion=org, funcion=funcion, clave=clave,
        creado_en__gte=timezone.now() - timedelta(seconds=ventana),
    ).count()
    if n >= limite:
        raise AILoopBrake(
            f"Freno anti-bucle: {n} llamadas de '{funcion}' en {ventana}s para '{clave or 'general'}'."
        )


# ---------- ejecución ----------
def ejecutar(org, funcion, operacion, *, usuario=None, clave="", ruta=None) -> AIOutcome:
    """Corre `operacion(adapter, modelo, ruta)` con el proveedor de la función y su fallback."""
    ruta = ruta or AITaskRoute.objects.filter(
        organizacion=org, funcion=funcion, activo=True
    ).select_related("proveedor", "fallback_proveedor").first()
    if not ruta:
        raise AIError(f"No hay un proveedor de IA configurado para la función '{funcion}'.")
    _freno_bucle(org, funcion, clave)

    candidatos = [(ruta.proveedor, ruta.modelo, False)]
    if ruta.fallback_proveedor_id and ruta.fallback_modelo:
        candidatos.append((ruta.fallback_proveedor, ruta.fallback_modelo, True))

    ultimo_error: AIError | None = None
    for proveedor, modelo, es_fb in candidatos:
        if not proveedor.activo:
            ultimo_error = AIError(f"El proveedor '{proveedor.nombre}' está desactivado.")
            continue
        antes = estado_consumo(proveedor)
        if antes["bloqueado"]:
            ultimo_error = AILimitExceeded(
                f"El proveedor '{proveedor.nombre}' alcanzó su tope de gasto."
            )
            continue
        try:
            res = operacion(AIProviderAdapter(proveedor), modelo, ruta)
        except AIError as exc:
            _registrar(org, funcion, clave, proveedor, modelo, None, usuario, str(exc))
            ultimo_error = exc
            continue
        costo = proveedor.calcular_costo(modelo, res.tokens_in, res.tokens_out)
        _registrar(org, funcion, clave, proveedor, modelo, res, usuario, "", costo)
        if not antes["alerta_80"] and estado_consumo(proveedor)["alerta_80"]:
            logger.warning("Proveedor de IA '%s' superó el 80%% de su tope.", proveedor.nombre)
        return AIOutcome(res, proveedor, modelo, costo, es_fb)
    raise ultimo_error or AIError("No se pudo ejecutar la función de IA.")


def _registrar(org, funcion, clave, proveedor, modelo, res, usuario, error, costo=Decimal("0")):
    AIUsageLog.objects.create(
        organizacion=org, funcion=funcion, clave=clave, proveedor=proveedor, modelo=modelo,
        tokens_entrada=res.tokens_in if res else 0, tokens_salida=res.tokens_out if res else 0,
        costo_usd=costo, exito=res is not None, es_mock=bool(res and res.mock),
        error=error[:300], usuario=usuario,
    )


def chat(org, funcion, mensajes, *, system="", usuario=None, clave="") -> AIOutcome:
    return ejecutar(
        org, funcion,
        lambda ad, modelo, r: ad.chat(
            mensajes, modelo, system=system, temperatura=r.temperatura, max_tokens=r.max_tokens
        ),
        usuario=usuario, clave=clave,
    )


def transcribir(org, audio: bytes, nombre: str, *, usuario=None) -> AIOutcome:
    return ejecutar(org, "transcripcion", lambda ad, m, r: ad.transcribe(audio, nombre, m),
                    usuario=usuario)


def ocr(org, imagen: bytes, mime: str, *, usuario=None) -> AIOutcome:
    return ejecutar(org, "ocr", lambda ad, m, r: ad.ocr(imagen, mime, m), usuario=usuario)


def embeddings(org, textos: list[str], *, usuario=None) -> AIOutcome:
    return ejecutar(org, "embeddings", lambda ad, m, r: ad.embed(textos, m), usuario=usuario)


# ---------- prompts ----------
class _Seguro(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def render_prompt(org, clave: str, **variables) -> str:
    p = AIPrompt.objects.filter(organizacion=org, clave=clave, activo=True).first()
    if not p:
        raise AIError(f"No existe el prompt activo '{clave}'.")
    return p.contenido.format_map(_Seguro(variables))


# ---------- RAG ----------
def dividir_texto(texto: str, tam: int = 800, solape: int = 100) -> list[str]:
    texto = re.sub(r"[ \t]+", " ", texto).strip()
    out, i = [], 0
    while i < len(texto):
        fin = min(len(texto), i + tam)
        if fin < len(texto):  # corta en el último espacio para no partir palabras
            corte = texto.rfind(" ", i + tam // 2, fin)
            fin = corte if corte > 0 else fin
        out.append(texto[i:fin].strip())
        if fin >= len(texto):
            break
        i = max(fin - solape, i + 1)
    return [c for c in out if c]


def indexar_documento(doc: KnowledgeDocument, usuario=None) -> int:
    doc.fragmentos.all().delete()
    try:
        trozos = dividir_texto(doc.contenido)
        vecs = embeddings(doc.organizacion, trozos, usuario=usuario).resultado.vectores
        if len(vecs) != len(trozos):
            raise AIError("El proveedor devolvió un número de embeddings inesperado.")
        if any(len(v) != settings.AI_EMBEDDING_DIMS for v in vecs):
            raise AIError(
                f"El modelo de embeddings debe devolver {settings.AI_EMBEDDING_DIMS} dimensiones."
            )
    except AIError as exc:
        doc.estado, doc.error = KnowledgeDocument.Estado.ERROR, str(exc)[:300]
        doc.save(update_fields=["estado", "error", "actualizado_en"])
        raise
    KnowledgeChunk.objects.bulk_create(
        KnowledgeChunk(documento=doc, orden=i, texto=t, embedding=v)
        for i, (t, v) in enumerate(zip(trozos, vecs, strict=True))
    )
    doc.estado, doc.error = KnowledgeDocument.Estado.INDEXADO, ""
    doc.save(update_fields=["estado", "error", "actualizado_en"])
    return len(trozos)


def _coseno(a, b) -> float:
    na, nb = sum(x * x for x in a) ** 0.5, sum(x * x for x in b) ** 0.5
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb) if na and nb else 0.0


def buscar_conocimiento(org, consulta: str, k: int = 4, usuario=None) -> list[dict]:
    if not org or not getattr(org, "activo", True):
        raise AIError("La organización no se encuentra activa.")
    q = embeddings(org, [consulta], usuario=usuario).resultado.vectores[0]
    if len(q) != settings.AI_EMBEDDING_DIMS:
        raise AIError(f"El modelo de embeddings debe devolver {settings.AI_EMBEDDING_DIMS} dimensiones.")
    chunks = KnowledgeChunk.objects.filter(
        documento__organizacion=org, documento__estado=KnowledgeDocument.Estado.INDEXADO
    ).select_related("documento")
    if connection.vendor == "postgresql":
        top = [(1 - c.distancia, c) for c in chunks.annotate(
            distancia=CosineDistance("embedding", q)).order_by("distancia")[:k]]
    else:  # solo SQLite de pruebas locales: sin pgvector
        top = sorted(((_coseno(q, c.embedding), c) for c in chunks), key=lambda x: -x[0])[:k]
    return [
        {"documento_id": c.documento_id, "titulo": c.documento.titulo, "orden": c.orden,
         "texto": c.texto, "puntaje": round(float(s), 4)}
        for s, c in top
    ]
