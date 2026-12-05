"""Adaptador Graph API para moderación, respuestas y publicaciones.

Con `OUTBOUND_MODE != live` no hay llamadas externas: cada intento queda en `OutboundCapture`.
"""
import uuid
from dataclasses import dataclass

import httpx
from django.conf import settings

from apps.channels.adapters import DEFAULT_META_GRAPH_URL, DEFAULT_META_GRAPH_VERSION
from apps.channels.models import Channel, OutboundCapture


@dataclass
class GraphResult:
    ok: bool
    external_id: str = ""
    error: str = ""


def llamar(canal: Channel, metodo: str, ruta: str, payload: dict, *, tipo: str, destinatario: str) -> GraphResult:
    cfg = canal.configuracion or {}
    base = (canal.api_base_url or DEFAULT_META_GRAPH_URL).rstrip("/")
    url = f"{base}/{cfg.get('graph_api_version') or DEFAULT_META_GRAPH_VERSION}/{ruta.lstrip('/')}"
    live = settings.OUTBOUND_MODE == "live"

    def registrar(estado, *, ext_id="", respuesta=None, error=""):
        OutboundCapture.objects.create(
            organizacion=canal.organizacion, canal=canal,
            modo=OutboundCapture.Modo.LIVE if live else OutboundCapture.Modo.CAPTURA,
            destinatario=destinatario, tipo_mensaje=tipo, endpoint_url=f"{metodo} {url}",
            payload=payload, respuesta_simulada=respuesta or {}, external_message_id=ext_id,
            estado=estado, error=error,
        )

    if not live:
        sim = f"cap_{tipo}_{uuid.uuid4().hex[:12]}"
        registrar(OutboundCapture.Estado.CAPTURADO, ext_id=sim, respuesta={"captured": True, "id": sim})
        return GraphResult(True, sim)

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.request(
                metodo, url, json=payload, headers={"Authorization": f"Bearer {canal.access_token}"}
            )
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
        ext = str(data.get("id") or data.get("post_id") or data.get("message_id") or "")
        registrar(OutboundCapture.Estado.ENVIADO, ext_id=ext, respuesta=data)
        return GraphResult(True, ext)
    except httpx.HTTPError as exc:
        registrar(OutboundCapture.Estado.ERROR, error=str(exc))
        return GraphResult(False, error=str(exc))


def _ig(canal: Channel) -> bool:
    return canal.tipo == Channel.TipoCanal.INSTAGRAM


def ocultar(canal, comment_id, oculto=True) -> GraphResult:
    campo = {"hide": oculto} if _ig(canal) else {"is_hidden": oculto}
    return llamar(canal, "POST", comment_id, campo, tipo="comment_hide", destinatario=comment_id)


def eliminar(canal, comment_id) -> GraphResult:
    return llamar(canal, "DELETE", comment_id, {}, tipo="comment_delete", destinatario=comment_id)


def responder(canal, comment_id, texto) -> GraphResult:
    sub = "replies" if _ig(canal) else "comments"
    return llamar(canal, "POST", f"{comment_id}/{sub}", {"message": texto}, tipo="comment", destinatario=comment_id)


def mensaje_privado(canal, comment_id, texto) -> GraphResult:
    """Comment-to-DM: respuesta privada ligada al comentario (ventana de 7 días de Meta)."""
    payload = {"recipient": {"comment_id": comment_id}, "message": {"text": texto}}
    return llamar(canal, "POST", f"{canal.external_id}/messages", payload, tipo="private_reply", destinatario=comment_id)


def publicar(canal, texto, media_url="", media_tipo="") -> GraphResult:
    dest, pid = canal.external_id, canal.external_id
    if _ig(canal):
        if not media_url:
            return GraphResult(False, error="Instagram requiere una imagen o video adjunto.")
        cuerpo = {"caption": texto}
        cuerpo.update({"video_url": media_url, "media_type": "REELS"} if media_tipo == "video" else {"image_url": media_url})
        paso1 = llamar(canal, "POST", f"{pid}/media", cuerpo, tipo="post_media", destinatario=dest)
        if not paso1.ok:
            return paso1
        return llamar(canal, "POST", f"{pid}/media_publish", {"creation_id": paso1.external_id}, tipo="post", destinatario=dest)
    if media_url and media_tipo == "video":
        return llamar(canal, "POST", f"{pid}/videos", {"file_url": media_url, "description": texto}, tipo="post", destinatario=dest)
    if media_url:
        return llamar(canal, "POST", f"{pid}/photos", {"url": media_url, "caption": texto}, tipo="post", destinatario=dest)
    return llamar(canal, "POST", f"{pid}/feed", {"message": texto}, tipo="post", destinatario=dest)
