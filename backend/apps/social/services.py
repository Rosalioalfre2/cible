import logging
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.channels.models import Channel
from apps.core.models import Organization
from apps.core.tenancy import org_context
from apps.social import graph
from apps.social.models import TIPOS_SOCIALES, Comment, CommentRule, ScheduledPost

logger = logging.getLogger("apps.social")


# ---------- Ingesta de comentarios ----------

def extraer_comentarios(payload: dict, tipo_canal: str) -> list[dict]:
    """Normaliza eventos `feed` (Facebook) y `comments` (Instagram) de un webhook Meta."""
    esperado = {Channel.TipoCanal.MESSENGER: "page", Channel.TipoCanal.INSTAGRAM: "instagram"}[tipo_canal]
    if payload.get("object") != esperado:
        return []
    out = []
    for entry in payload.get("entry") or []:
        for ch in entry.get("changes") or []:
            v = ch.get("value") or {}
            if ch.get("field") == "feed" and v.get("item") == "comment":
                post, parent = str(v.get("post_id") or ""), str(v.get("parent_id") or "")
                out.append({
                    "entry_id": str(entry.get("id") or ""), "verb": v.get("verb", "add"),
                    "id": str(v.get("comment_id") or ""), "post": post,
                    "parent": parent if parent != post else "",
                    "autor_id": str((v.get("from") or {}).get("id") or ""),
                    "autor": (v.get("from") or {}).get("name", ""),
                    "texto": v.get("message", ""), "ts": v.get("created_time"),
                })
            elif ch.get("field") == "comments":
                out.append({
                    "entry_id": str(entry.get("id") or ""), "verb": "add", "id": str(v.get("id") or ""),
                    "post": str((v.get("media") or {}).get("id") or ""), "parent": str(v.get("parent_id") or ""),
                    "autor_id": str((v.get("from") or {}).get("id") or ""),
                    "autor": (v.get("from") or {}).get("username", ""),
                    "texto": v.get("text", ""), "ts": None,
                })
    return [e for e in out if e["id"]]


def _fecha(ts):
    if isinstance(ts, (int, float)) or (isinstance(ts, str) and ts.isdigit()):
        return datetime.fromtimestamp(int(ts), tz=UTC)
    return None


def on_meta_webhook(sender, channel: Channel, payload: dict, **kwargs):
    """Receptor de la señal `meta_webhook_recibido` (firma HMAC ya verificada)."""
    if channel.tipo not in TIPOS_SOCIALES:
        return
    for ev in extraer_comentarios(payload, channel.tipo):
        if channel.external_id and ev["entry_id"] and ev["entry_id"] != channel.external_id:
            continue
        if ev["verb"] == "remove":
            Comment.objects.filter(canal=channel, external_id=ev["id"]).update(estado=Comment.Estado.ELIMINADO)
            continue
        if ev["verb"] != "add":
            continue
        try:
            comentario, nuevo = Comment.objects.get_or_create(
                canal=channel, external_id=ev["id"],
                defaults={
                    "organizacion": channel.organizacion, "post_external_id": ev["post"],
                    "parent_external_id": ev["parent"], "autor_external_id": ev["autor_id"],
                    "autor_nombre": ev["autor"][:160], "texto": ev["texto"],
                    "comentado_en": _fecha(ev["ts"]) or timezone.now(),
                },
            )
        except IntegrityError:
            continue
        # Solo comentarios de primer nivel y de terceros: evita bucles con nuestras propias respuestas.
        if nuevo and not ev["parent"] and ev["autor_id"] != channel.external_id:
            encolar_reglas(comentario.id)


def encolar_reglas(comentario_id: int) -> None:
    if getattr(settings, "FLOWS_SYNC", False):
        aplicar_reglas(comentario_id)
    else:
        from apps.social.tasks import aplicar_reglas_task

        transaction.on_commit(lambda: aplicar_reglas_task.defer(comentario_id=comentario_id))


# ---------- Reglas de respuesta automática / Comment-to-DM ----------

def _coincide(regla: CommentRule, texto: str) -> bool:
    claves = [str(k).strip().lower() for k in (regla.palabras_clave or []) if str(k).strip()]
    return not claves or any(k in texto.lower() for k in claves)


def regla_aplicable(comentario: Comment) -> CommentRule | None:
    reglas = CommentRule.objects.filter(organizacion=comentario.organizacion, activa=True).filter(
        canal__isnull=True
    ) | CommentRule.objects.filter(organizacion=comentario.organizacion, activa=True, canal=comentario.canal)
    for r in reglas.order_by("prioridad", "id"):
        if not _coincide(r, comentario.texto):
            continue
        desde = timezone.now() - timedelta(hours=r.cooldown_horas)
        repetida = Comment.objects.filter(
            regla=r, autor_external_id=comentario.autor_external_id, recibido_en__gte=desde
        ).exclude(pk=comentario.pk).exists()
        return None if repetida else r  # la primera coincidente decide
    return None


def aplicar_reglas(comentario_id: int) -> None:
    c = (
        Comment.objects.unscoped()
        .select_related("canal", "organizacion")
        .filter(pk=comentario_id)
        .first()
    )
    if not c or not c.organizacion.activo or c.regla_id or c.estado != Comment.Estado.VISIBLE:
        return
    with org_context(c.organizacion):
        r = regla_aplicable(c)
        if not r:
            return
        c.regla = r
        c.save(update_fields=["regla"])
        if r.accion == CommentRule.Accion.RESPONDER and r.respuesta_texto:
            responder_comentario(c, r.respuesta_texto)
        elif r.accion == CommentRule.Accion.OCULTAR:
            moderar(c, "ocultar")
        if r.enviar_dm and r.dm_texto and c.autor_external_id:
            res = graph.mensaje_privado(c.canal, c.external_id, r.dm_texto)
            if res.ok:
                c.dm_enviado_en = timezone.now()
                c.save(update_fields=["dm_enviado_en"])


# ---------- Moderación ----------

def responder_comentario(c: Comment, texto: str) -> graph.GraphResult:
    res = graph.responder(c.canal, c.external_id, texto)
    if res.ok:
        c.respuesta_texto, c.respondido_en = texto, timezone.now()
        c.save(update_fields=["respuesta_texto", "respondido_en"])
    return res


def moderar(c: Comment, accion: str) -> graph.GraphResult:
    """accion: ocultar | mostrar | eliminar."""
    if accion == "eliminar":
        res, estado = graph.eliminar(c.canal, c.external_id), Comment.Estado.ELIMINADO
    else:
        oculto = accion == "ocultar"
        res = graph.ocultar(c.canal, c.external_id, oculto)
        estado = Comment.Estado.OCULTO if oculto else Comment.Estado.VISIBLE
    if res.ok:
        c.estado = estado
        c.save(update_fields=["estado"])
    return res


# ---------- Calendario de contenido ----------

BACKOFF_MINUTOS = 5


def _media_url(post: ScheduledPost) -> str:
    if not post.adjunto:
        return ""
    return f"{getattr(settings, 'PUBLIC_BASE_URL', '').rstrip('/')}{post.adjunto.url}"


def publicar_post(post_id: int) -> bool:
    """Reclama la publicación (skip_locked), la envía y aplica reintentos con backoff lineal."""
    with transaction.atomic():
        post = (
            ScheduledPost.objects.unscoped()
            .select_for_update(skip_locked=True)
            .select_related("canal", "organizacion", "canal__organizacion")
            .filter(
                pk=post_id,
                estado=ScheduledPost.Estado.PROGRAMADA,
                organizacion__estado=Organization.Estado.ACTIVA,
            )
            .first()
        )
        if not post:
            return False
        post.estado = ScheduledPost.Estado.PUBLICANDO
        post.intentos += 1
        post.save(update_fields=["estado", "intentos"])
    with org_context(post.organizacion):
        if getattr(settings, "OUTBOUND_MODE", "captura") == "live" and post.adjunto and not getattr(settings, "PUBLIC_BASE_URL", ""):
            res = graph.GraphResult(False, error="Falta PUBLIC_BASE_URL para exponer el adjunto a Meta.")
        else:
            res = graph.publicar(post.canal, post.texto, _media_url(post), post.adjunto_tipo)
        if res.ok:
            post.estado, post.external_post_id = ScheduledPost.Estado.PUBLICADA, res.external_id
            post.publicada_en, post.ultimo_error = timezone.now(), ""
        else:
            post.ultimo_error = res.error[:1000]
            if post.intentos < post.max_intentos:
                post.estado = ScheduledPost.Estado.PROGRAMADA
                post.programada_en = timezone.now() + timedelta(minutes=BACKOFF_MINUTOS * post.intentos)
            else:
                post.estado = ScheduledPost.Estado.FALLIDA
        post.save(update_fields=["estado", "external_post_id", "publicada_en", "ultimo_error", "programada_en"])
        return res.ok


def publicar_vencidas() -> int:
    ids = (
        ScheduledPost.objects.unscoped()
        .filter(
            estado=ScheduledPost.Estado.PROGRAMADA,
            programada_en__lte=timezone.now(),
            organizacion__estado=Organization.Estado.ACTIVA,
        )
        .values_list("id", flat=True)
    )
    return sum(publicar_post(i) for i in list(ids))
