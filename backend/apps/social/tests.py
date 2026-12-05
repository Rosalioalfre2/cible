import io
import json
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.channels.meta import compute_meta_hmac_signature
from apps.channels.models import Channel, OutboundCapture
from apps.core.models import Organization, Role, User
from apps.social import graph, services
from apps.social.models import Comment, CommentRule, ScheduledPost

SECRET = "s3cret"
def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (2, 2), "red").save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def env(db, settings, tmp_path):
    settings.OUTBOUND_MODE = "captura"
    settings.FLOWS_SYNC = True
    settings.MEDIA_ROOT = tmp_path
    call_command("seed_permisos")
    org = Organization.objects.first()
    mk = lambda email, rol: User.objects.create_user(  # noqa: E731
        email=email, password="SuperPassword2026!", nombre_completo=rol, organizacion=org,
        rol=Role.objects.get(organizacion=org, nombre=rol),
    )
    fb = Channel.objects.create(organizacion=org, nombre="Página", tipo="messenger", external_id="PAGE1")
    fb.app_secret = SECRET
    fb.save()
    ig = Channel.objects.create(organizacion=org, nombre="IG", tipo="instagram", external_id="IG1")
    return {"org": org, "admin": mk("a@ong.org", "Administrador"), "asesor": mk("b@ong.org", "Asesor de Atención"), "fb": fb, "ig": ig}


def _api(u):
    c = APIClient()
    c.force_authenticate(user=u)
    return c


def _webhook(canal, payload, secret=SECRET):
    body = json.dumps(payload).encode()
    return APIClient().post(
        f"/api/channels/webhooks/meta/{canal.webhook_public_token}/", data=body, content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(body, secret),
    )


def _fb_comment(cid="C1", autor="U1", texto="Hola, precio?", parent="P_1"):
    return {"object": "page", "entry": [{"id": "PAGE1", "changes": [{"field": "feed", "value": {
        "item": "comment", "verb": "add", "comment_id": cid, "post_id": "P_1", "parent_id": parent,
        "from": {"id": autor, "name": "Ana"}, "message": texto, "created_time": 1760000000}}]}]}


def test_webhook_firma_invalida_no_crea_comentario(env):
    assert _webhook(env["fb"], _fb_comment(), secret="otro").status_code == 403
    assert Comment.objects.count() == 0


def test_ingesta_idempotente_y_regla_responde_y_dm(env):
    CommentRule.objects.create(
        organizacion=env["org"], nombre="Precios", palabras_clave=["precio"], accion="responder",
        respuesta_texto="Te escribimos al privado", enviar_dm=True, dm_texto="Hola, aquí la info",
    )
    for _ in range(2):
        assert _webhook(env["fb"], _fb_comment()).status_code == 200
    c = Comment.objects.get()
    assert c.respuesta_texto == "Te escribimos al privado" and c.dm_enviado_en and c.regla
    tipos = sorted(OutboundCapture.objects.values_list("tipo_mensaje", flat=True))
    assert tipos == ["comment", "private_reply"]  # captura: sin llamadas externas, una sola vez


def test_cooldown_ignora_propios_y_respuestas(env):
    CommentRule.objects.create(organizacion=env["org"], nombre="Todo", accion="responder", respuesta_texto="Gracias")
    _webhook(env["fb"], _fb_comment("C1"))
    _webhook(env["fb"], _fb_comment("C2"))  # mismo autor dentro del cooldown
    _webhook(env["fb"], _fb_comment("C3", autor="PAGE1"))  # propio
    _webhook(env["fb"], _fb_comment("C4", autor="U9", parent="C1"))  # respuesta anidada
    assert OutboundCapture.objects.filter(tipo_mensaje="comment").count() == 1


def test_instagram_comentario_y_moderacion_api(env):
    payload = {"object": "instagram", "entry": [{"id": "IG1", "changes": [{"field": "comments", "value": {
        "id": "IC1", "text": "spam", "from": {"id": "9", "username": "bot"}, "media": {"id": "M1"}}}]}]}
    env["ig"].app_secret = SECRET
    env["ig"].save()
    assert _webhook(env["ig"], payload).status_code == 200
    c = Comment.objects.get(external_id="IC1")
    assert (c.autor_nombre, c.post_external_id, c.canal_id) == ("bot", "M1", env["ig"].id)

    api = _api(env["admin"])
    r = api.post(f"/api/social/comentarios/{c.id}/ocultar/")
    assert r.status_code == 200 and r.data["estado"] == "oculto"
    assert OutboundCapture.objects.get(tipo_mensaje="comment_hide").payload == {"hide": True}
    r = api.post(f"/api/social/comentarios/{c.id}/responder/", {"texto": "Gracias"}, format="json")
    assert r.status_code == 200 and r.data["respuesta_texto"] == "Gracias"
    assert api.post(f"/api/social/comentarios/{c.id}/responder/", {}, format="json").status_code == 400
    assert api.post(f"/api/social/comentarios/{c.id}/eliminar/").data["estado"] == "eliminado"
    assert api.get("/api/social/comentarios/?estado=eliminado").data["count"] == 1


def test_rbac_asesor_sin_permisos_sociales(env):
    api = _api(env["asesor"])
    assert api.get("/api/social/comentarios/").status_code == 403
    assert api.post("/api/social/reglas/", {}, format="json").status_code == 403
    assert api.get("/api/social/publicaciones/").status_code == 403


def test_regla_valida_y_aislamiento_de_canal(env):
    api = _api(env["admin"])
    r = api.post("/api/social/reglas/", {"nombre": "x", "accion": "responder"}, format="json")
    assert r.status_code == 400 and "respuesta_texto" in r.data["errors"]
    wa = Channel.objects.create(organizacion=env["org"], nombre="WA", tipo="whatsapp_cloud", external_id="1")
    r = api.post("/api/social/reglas/", {"nombre": "x", "accion": "ocultar", "canal": wa.id}, format="json")
    assert r.status_code == 400 and "canal" in r.data["errors"]


def _post(api, canal, **extra):
    when = (timezone.now() + timedelta(days=1)).isoformat()
    data = {"canal": canal.id, "texto": "Hola mundo", "programada_en": when, **extra}
    return api.post("/api/social/publicaciones/", data, format="multipart")


def test_publicacion_adjunto_validado_e_instagram_requiere_media(env):
    api = _api(env["admin"])
    assert _post(api, env["ig"]).status_code == 400
    mal = SimpleUploadedFile("a.png", b"no-es-png", content_type="image/png")
    assert _post(api, env["ig"], adjunto=mal).status_code == 400
    ok = SimpleUploadedFile("a.png", _png(), content_type="image/png")
    r = _post(api, env["ig"], adjunto=ok)
    assert r.status_code == 201, r.data
    assert r.data["estado"] == "programada" and r.data["adjunto_tipo"] == "image"


def test_publicar_vencidas_en_captura_y_reintentos(env, monkeypatch):
    p = ScheduledPost.objects.create(
        organizacion=env["org"], canal=env["fb"], texto="Hoy", estado="programada",
        programada_en=timezone.now() - timedelta(minutes=1),
    )
    futura = ScheduledPost.objects.create(
        organizacion=env["org"], canal=env["fb"], texto="Mañana", estado="programada",
        programada_en=timezone.now() + timedelta(days=1),
    )
    assert services.publicar_vencidas() == 1
    p.refresh_from_db()
    assert p.estado == "publicada" and p.external_post_id.startswith("cap_post")
    futura.refresh_from_db()
    assert futura.estado == "programada"

    monkeypatch.setattr(graph, "publicar", lambda *a, **k: graph.GraphResult(False, error="boom"))
    f = ScheduledPost.objects.create(
        organizacion=env["org"], canal=env["fb"], texto="X", estado="programada", max_intentos=2,
        programada_en=timezone.now() - timedelta(minutes=1),
    )
    services.publicar_post(f.id)
    f.refresh_from_db()
    assert (f.estado, f.intentos, f.ultimo_error) == ("programada", 1, "boom") and f.programada_en > timezone.now()
    ScheduledPost.objects.filter(pk=f.pk).update(programada_en=timezone.now() - timedelta(seconds=1))
    services.publicar_post(f.id)
    f.refresh_from_db()
    assert (f.estado, f.intentos) == ("fallida", 2)


def test_publicar_ahora_cancelar_y_edicion_bloqueada(env):
    api = _api(env["admin"])
    pid = _post(api, env["fb"]).data["id"]
    r = api.post(f"/api/social/publicaciones/{pid}/publicar-ahora/")
    assert r.status_code == 200 and r.data["estado"] == "publicada"
    assert api.post(f"/api/social/publicaciones/{pid}/cancelar/").status_code == 409
    assert api.patch(f"/api/social/publicaciones/{pid}/", {"texto": "z"}, format="json").status_code == 400
    assert api.get("/api/social/publicaciones/").data["count"] == 1
