from decimal import Decimal

import httpx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.core.crypto import decrypt_secret
from apps.core.models import Organization, Role, User

from . import adapters, services
from .models import AIPrompt, AIProviderConfig, AITaskRoute, AIUsageLog, KnowledgeDocument


@pytest.fixture
def env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    mk = lambda email, rol: User.objects.create_user(  # noqa: E731
        email=email, password="Pass2026!!x", nombre_completo=email, organizacion=org,
        rol=Role.objects.get(organizacion=org, nombre=rol))
    admin, asesor = mk("a@ong.org", "Administrador"), mk("b@ong.org", "Asesor de Atención")
    c = APIClient()
    c.force_authenticate(admin)
    c2 = APIClient()
    c2.force_authenticate(asesor)
    return {"org": org, "admin": admin, "c": c, "asesor": c2}


def _prov(org, nombre="P1", **kw):
    return AIProviderConfig.objects.create(
        organizacion=org, nombre=nombre, tipo="openai", modelos=["m1"], **kw)


def _ruta(org, prov, funcion="copiloto", **kw):
    return AITaskRoute.objects.create(organizacion=org, funcion=funcion, proveedor=prov,
                                      modelo="m1", **kw)


def test_api_key_cifrada_y_enmascarada(env):
    r = env["c"].post("/api/ia/proveedores/", {"nombre": "OA", "tipo": "openai", "api_key": "sk-secreta-1234"},
                      format="json")
    assert r.status_code == 201, r.data
    assert "api_key" not in r.data and r.data["modo_mock"] is False
    p = AIProviderConfig.objects.get(pk=r.data["id"])
    assert p.api_key_cifrada != "sk-secreta-1234"
    assert decrypt_secret(p.api_key_cifrada) == "sk-secreta-1234"
    assert "secreta" not in str(r.data)


def test_rbac_asesor_bloqueado(env):
    assert env["asesor"].get("/api/ia/proveedores/").status_code == 403
    assert env["asesor"].post("/api/ia/simulador/", {"mensaje": "x"}, format="json").status_code == 403


def test_openai_compatible_requiere_base_url(env):
    r = env["c"].post("/api/ia/proveedores/", {"nombre": "L", "tipo": "openai_compatible"}, format="json")
    assert r.status_code == 400


def test_aislamiento_por_organizacion(env):
    otra = Organization.objects.create(id=99, nombre="Otra")
    AIProviderConfig.objects.create(organizacion=otra, nombre="X", tipo="openai")
    assert env["c"].get("/api/ia/proveedores/").data["results"] == []


def test_simulador_mock_registra_uso(env):
    prov = _prov(env["org"], precios={"m1": {"entrada": 1000, "salida": 2000}})
    _ruta(env["org"], prov, "simulador")
    AIPrompt.objects.create(organizacion=env["org"], clave="saludo", nombre="S",
                            contenido="Eres amable con {nombre}")
    r = env["c"].post("/api/ia/simulador/", {"mensaje": "hola", "prompt_clave": "saludo",
                                             "variables": {"nombre": "Ana"}}, format="json")
    assert r.status_code == 200, r.data
    assert r.data["mock"] is True and r.data["respuesta"].startswith("[MOCK:m1]")
    log = AIUsageLog.objects.get()
    assert log.es_mock and log.tokens_entrada > 0 and log.costo_usd > 0


def test_simulador_sin_ruta_da_422(env):
    r = env["c"].post("/api/ia/simulador/", {"mensaje": "hola"}, format="json")
    assert r.status_code == 422


def test_fallback_cuando_falla_primario(env, monkeypatch):
    p1, p2 = _prov(env["org"], "P1"), _prov(env["org"], "P2")
    _ruta(env["org"], p1, fallback_proveedor=p2, fallback_modelo="m2")
    orig = adapters.AIProviderAdapter.chat

    def chat(self, *a, **k):
        if self.config.nombre == "P1":
            raise adapters.AIError("caído")
        return orig(self, *a, **k)

    monkeypatch.setattr(adapters.AIProviderAdapter, "chat", chat)
    out = services.chat(env["org"], "copiloto", [{"role": "user", "content": "hi"}])
    assert out.fallback_usado and out.proveedor.nombre == "P2"
    assert list(AIUsageLog.objects.order_by("id").values_list("exito", flat=True)) == [False, True]


def test_tope_diario_bloquea_y_alerta_80(env):
    prov = _prov(env["org"], tope_diario_usd=Decimal("10"), precios={"m1": {"entrada": 0, "salida": 0}})
    _ruta(env["org"], prov)
    AIUsageLog.objects.create(organizacion=env["org"], funcion="copiloto", proveedor=prov,
                              costo_usd=Decimal("8.5"))
    st = services.estado_consumo(prov)
    assert st["alerta_80"] and not st["bloqueado"] and st["diario"]["porcentaje"] == 85.0
    AIUsageLog.objects.create(organizacion=env["org"], funcion="copiloto", proveedor=prov,
                              costo_usd=Decimal("2"))
    with pytest.raises(services.AILimitExceeded):
        services.chat(env["org"], "copiloto", [{"role": "user", "content": "hi"}])
    r = env["c"].get("/api/ia/consumo/")
    assert r.data["proveedores"][0]["bloqueado"] is True


def test_freno_anti_bucle(env, settings):
    settings.AI_LOOP_LIMIT = 3
    _ruta(env["org"], _prov(env["org"]))
    for _ in range(3):
        services.chat(env["org"], "copiloto", [{"role": "user", "content": "x"}], clave="conv-1")
    with pytest.raises(services.AILoopBrake):
        services.chat(env["org"], "copiloto", [{"role": "user", "content": "x"}], clave="conv-1")
    services.chat(env["org"], "copiloto", [{"role": "user", "content": "x"}], clave="conv-2")


def test_rag_indexa_y_busca(env):
    prov = _prov(env["org"])
    _ruta(env["org"], prov, "embeddings")
    for t, c in [("Horarios", "Atendemos de lunes a viernes de 8 a 5 en la oficina central"),
                 ("Donaciones", "Puedes donar por transferencia bancaria o en línea con tarjeta")]:
        r = env["c"].post("/api/ia/conocimiento/", {"titulo": t, "contenido": c}, format="json")
        assert r.status_code == 201 and r.data["estado"] == "indexado" and r.data["fragmentos_count"] == 1
    r = env["c"].post("/api/ia/conocimiento/buscar/", {"consulta": "horarios de atención lunes viernes", "k": 1},
                      format="json")
    assert r.data["resultados"][0]["titulo"] == "Horarios"


def test_documento_queda_en_error_sin_ruta(env):
    r = env["c"].post("/api/ia/conocimiento/", {"titulo": "T", "contenido": "algo"}, format="json")
    assert r.status_code == 201 and r.data["estado"] == "error"
    assert KnowledgeDocument.objects.get().error


def test_dividir_texto_solapa():
    texto = " ".join(f"palabra{i}" for i in range(400))
    trozos = services.dividir_texto(texto, tam=200, solape=40)
    assert len(trozos) > 5 and all(len(t) <= 200 for t in trozos)


def test_transcripcion_y_ocr_mock(env):
    prov = _prov(env["org"])
    _ruta(env["org"], prov, "transcripcion")
    _ruta(env["org"], prov, "ocr")
    r = env["c"].post("/api/ia/transcribir/", {"archivo": SimpleUploadedFile("a.mp3", b"123")},
                      format="multipart")
    assert r.status_code == 200 and "a.mp3" in r.data["respuesta"]
    r = env["c"].post("/api/ia/ocr/", {"archivo": SimpleUploadedFile("a.png", b"1", content_type="image/png")},
                      format="multipart")
    assert r.status_code == 200 and r.data["mock"]
    r = env["c"].post("/api/ia/ocr/", {"archivo": SimpleUploadedFile("a.txt", b"1", content_type="text/plain")},
                      format="multipart")
    assert r.status_code == 400


def test_adaptador_real_openai_con_transporte_simulado(env, monkeypatch):
    from apps.core.crypto import encrypt_secret

    visto = {}

    def handler(req: httpx.Request):
        visto["auth"], visto["url"] = req.headers["authorization"], str(req.url)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hola"}}],
                                         "usage": {"prompt_tokens": 5, "completion_tokens": 2}})

    monkeypatch.setattr(adapters, "_http", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    prov = _prov(env["org"], api_key_cifrada=encrypt_secret("sk-x"))
    res = adapters.AIProviderAdapter(prov).chat([{"role": "user", "content": "hi"}], "m1", system="s")
    assert (res.texto, res.tokens_in, res.tokens_out, res.mock) == ("hola", 5, 2, False)
    assert visto["auth"] == "Bearer sk-x" and visto["url"].endswith("/chat/completions")


def test_adaptador_anthropic_y_google_parsean(env, monkeypatch):
    from apps.core.crypto import encrypt_secret

    def handler(req: httpx.Request):
        if "anthropic" in req.url.host:
            return httpx.Response(200, json={"content": [{"type": "text", "text": "A"}],
                                             "usage": {"input_tokens": 3, "output_tokens": 1}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "G"}]}}],
                                         "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 2}})

    monkeypatch.setattr(adapters, "_http", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    key = encrypt_secret("k")
    a = AIProviderConfig.objects.create(organizacion=env["org"], nombre="A", tipo="anthropic", api_key_cifrada=key)
    g = AIProviderConfig.objects.create(organizacion=env["org"], nombre="G", tipo="google", api_key_cifrada=key)
    msg = [{"role": "user", "content": "x"}]
    assert adapters.AIProviderAdapter(a).chat(msg, "c", system="s").texto == "A"
    r = adapters.AIProviderAdapter(g).chat(msg, "gem")
    assert (r.texto, r.tokens_in) == ("G", 4)
    with pytest.raises(adapters.AIError):
        adapters.AIProviderAdapter(a).embed(["x"], "m")


def test_probar_proveedor_y_rutas(env):
    prov = _prov(env["org"])
    assert env["c"].post(f"/api/ia/proveedores/{prov.id}/probar/").status_code == 200
    r = env["c"].post("/api/ia/rutas/", {"funcion": "copiloto", "proveedor": prov.id, "modelo": "m1"},
                      format="json")
    assert r.status_code == 201
    r = env["c"].post("/api/ia/rutas/", {"funcion": "copiloto", "proveedor": prov.id, "modelo": "m1"},
                      format="json")
    assert r.status_code == 400
    assert env["c"].get("/api/ia/funciones/").data["funciones"]
    assert env["c"].get("/api/ia/uso/").data["count"] == 1
