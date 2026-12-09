"""Copiloto del asesor: sugerencias de respuesta (con RAG) y resumen de conversación bajo demanda."""

import re

from apps.inbox.models import Conversation, Message

from . import services
from .adapters import AIError
from .models import ConversationSummary

MAX_MENSAJES = 30
N_SUGERENCIAS = 3
# Instrucciones por defecto; la organización puede sobrescribirlas con un AIPrompt activo (misma clave).
PROMPT_SUGERIR = (
    "Eres un asistente de atención al cliente. Redacta {n} respuestas breves, amables y distintas "
    "para que el asesor responda al último mensaje del contacto, en el mismo idioma. "
    "Devuelve cada respuesta en su propia línea, sin numeración ni comillas.\n"
    "Contexto de la base de conocimiento (puede estar vacío):\n{contexto}"
)
PROMPT_RESUMEN = (
    "Resume la conversación en español en máximo 5 viñetas: motivo del contacto, datos clave, "
    "acuerdos y pendientes."
)


def _transcripcion(conv: Conversation) -> list[Message]:
    msgs = conv.mensajes.exclude(direccion=Message.Direccion.SISTEMA).exclude(contenido="")
    return list(reversed(list(msgs.order_by("-creado_en", "-id")[:MAX_MENSAJES])))


def _como_chat(msgs: list[Message]) -> list[dict]:
    return [
        {"role": "user" if m.direccion == Message.Direccion.ENTRANTE else "assistant",
         "content": m.contenido}
        for m in msgs
    ]


def _prompt(org, clave: str, default: str, **vars_) -> str:
    try:
        return services.render_prompt(org, clave, **vars_)
    except AIError:
        return default.format(**vars_)


def _contexto_rag(org, consulta: str, usuario) -> str:
    try:
        trozos = services.buscar_conocimiento(org, consulta, k=3, usuario=usuario)
    except AIError:
        return ""  # sin ruta de embeddings / sin documentos: se sugiere sin contexto
    return "\n---\n".join(t["texto"] for t in trozos)


def _lineas(texto: str, n: int) -> list[str]:
    out = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", ln).strip().strip('"') for ln in texto.splitlines()]
    return [ln for ln in out if ln][:n]


def sugerir_respuestas(conv: Conversation, usuario) -> dict:
    """Devuelve {"sugerencias": [...], "usa_conocimiento": bool, "mock": bool}."""
    org = conv.organizacion
    msgs = _transcripcion(conv)
    ultimo = next((m.contenido for m in reversed(msgs) if m.direccion == Message.Direccion.ENTRANTE), "")
    if not ultimo:
        raise AIError("La conversación no tiene mensajes del contacto a los que responder.")
    contexto = _contexto_rag(org, ultimo, usuario)
    system = _prompt(org, "sugerir_respuestas", PROMPT_SUGERIR, n=N_SUGERENCIAS,
                     contexto=contexto or "(sin contexto)")
    out = services.chat(org, "copiloto", _como_chat(msgs), system=system, usuario=usuario,
                        clave=f"copiloto:{conv.id}")
    return {"sugerencias": _lineas(out.resultado.texto, N_SUGERENCIAS) or [out.resultado.texto.strip()],
            "usa_conocimiento": bool(contexto), "mock": out.resultado.mock}


def resumir_conversacion(conv: Conversation, usuario) -> ConversationSummary:
    org = conv.organizacion
    msgs = _transcripcion(conv)
    if not msgs:
        raise AIError("La conversación no tiene mensajes para resumir.")
    system = _prompt(org, "resumen_conversacion", PROMPT_RESUMEN)
    out = services.chat(org, "resumen", _como_chat(msgs), system=system, usuario=usuario,
                        clave=f"resumen:{conv.id}")
    return ConversationSummary.objects.create(
        organizacion=org, conversacion=conv,
        contacto_id=conv.contacto_id_ref if _contacto_valido(conv) else None,
        texto=out.resultado.texto.strip(), es_mock=out.resultado.mock,
        costo_usd=out.costo_usd, creado_por=usuario,
    )


def _contacto_valido(conv: Conversation) -> bool:
    from apps.contacts.models import Contact

    return bool(conv.contacto_id_ref) and Contact.objects.filter(
        pk=conv.contacto_id_ref, organizacion_id=conv.organizacion_id).exists()
