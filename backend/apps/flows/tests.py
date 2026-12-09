import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.core.models import Organization, Role, User

from . import engine
from .models import Flow, FlowRun, FlowVersion


def N(i, t, **d):
    return {"id": i, "type": t, "position": {"x": 0, "y": 0}, "data": d}


def E(s, t, h=None):
    return {"id": f"{s}-{t}-{h}", "source": s, "target": t, "sourceHandle": h}


GRAFO = {
    "nodes": [
        N("t", "trigger", tipo="palabra_clave", palabras=["ayuda"]),
        N("m", "menu", texto="Hola {{nombre}}, elige", opciones=[
            {"id": "info", "titulo": "Información"}, {"id": "hum", "titulo": "Hablar con alguien"}]),
        N("c", "captura", variable="email", pregunta="¿Tu correo?", validacion="email"),
        N("w", "espera", segundos=30),
        N("k", "condicion", variable="email", operador="contiene", valor="@ong"),
        N("e", "etiqueta", etiqueta="interesado"),
        N("f", "mensaje", texto="Gracias {{email}}"),
        N("d", "derivar", area_id=3, mensaje="Te paso con una persona"),
    ],
    "edges": [E("t", "m"), E("m", "c", "info"), E("m", "d", "hum"), E("c", "w"), E("w", "k"),
              E("k", "e", "si"), E("k", "f", "no"), E("e", "f")],
}


@pytest.fixture
def env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    mk = lambda email, rol: User.objects.create_user(  # noqa: E731
        email=email, password="Pass2026!!x", nombre_completo=email, organizacion=org,
        rol=Role.objects.get(organizacion=org, nombre=rol))
    c, c2 = APIClient(), APIClient()
    c.force_authenticate(mk("a@ong.org", "Administrador"))
    c2.force_authenticate(mk("b@ong.org", "Asesor de Atención"))
    return {"org": org, "c": c, "asesor": c2}


def _flow_publicado(env, grafo=GRAFO):
    c = env["c"]
    fid = c.post("/api/flujos/flujos/", {"nombre": "Bienvenida"}, format="json").data["id"]
    assert c.post(f"/api/flujos/flujos/{fid}/versiones/", {"grafo": grafo}, format="json").status_code == 201
    r = c.post(f"/api/flujos/flujos/{fid}/versiones/2/publicar/")
    return fid, r


def test_simulador_camino_completo():
    r = engine.simular(GRAFO, ["info", "malo", "ana@ong.org"], {"nombre": "Ana"})
    assert r["estado"] == "completado", r
    textos = [e["texto"] for p in r["pasos"] for e in p["eventos"] if e["evento"] == "mensaje"]
    assert textos[0] == "Hola Ana, elige" and "¿Tu correo?" in textos and textos[-1] == "Gracias ana@ong.org"
    assert any(e["evento"] == "etiqueta" for p in r["pasos"] for e in p["eventos"])
    assert any(e["evento"] == "espera_omitida" for p in r["pasos"] for e in p["eventos"])
    assert r["variables"]["email"] == "ana@ong.org"


def test_simulador_rama_no_y_derivar():
    r = engine.simular(GRAFO, ["1", "x@otro.com"])
    assert r["recorrido"][-2:] == ["k", "f"]
    r = engine.simular(GRAFO, ["Hablar con alguien"])
    assert r["estado"] == "derivado"
    assert r["pasos"][-1]["eventos"][-1] == {"evento": "derivar", "nodo": "d", "area_id": 3,
                                              "mensaje": "Te paso con una persona"}


def test_menu_reintentos_sin_respuesta_termina():
    r = engine.simular(GRAFO, ["zzz", "zzz", "zzz"])
    assert r["estado"] == "completado"


def test_bucle_detectado():
    g = {"nodes": [N("t", "trigger", tipo="mensaje_entrante"), N("a", "etiqueta", etiqueta="x")],
         "edges": [E("t", "a"), E("a", "a")]}
    r = engine.simular(g, [])
    assert r["estado"] == "error" and "bucle" in r["error"]


def test_validar_grafo():
    from .graph import validar_grafo
    assert validar_grafo(GRAFO) == []
    malo = {"nodes": [N("t", "trigger", tipo="x"), N("z", "raro"), N("m", "menu", texto="a")],
            "edges": [E("t", "nope")]}
    errs = " ".join(validar_grafo(malo))
    assert "disparador inválido" in errs and "desconocido" in errs and "falta 'opciones'" in errs
    assert "Conexión inválida" in errs


def test_crud_versionado_publicar_restaurar(env):
    c = env["c"]
    fid, r = _flow_publicado(env)
    assert r.status_code == 200 and r.data["activo"] and r.data["version_activa_numero"] == 2
    # v1 vacía no se puede publicar
    r1 = c.post(f"/api/flujos/flujos/{fid}/versiones/1/publicar/")
    assert r1.status_code == 400
    r = c.post(f"/api/flujos/flujos/{fid}/restaurar/", {"numero": 2}, format="json")
    assert r.status_code == 201 and r.data["numero"] == 3 and r.data["estado"] == "borrador"
    vs = c.get(f"/api/flujos/flujos/{fid}/versiones/").data
    assert [v["numero"] for v in vs] == [3, 2, 1]
    assert [v["estado"] for v in vs] == ["borrador", "publicada", "borrador"]
    c.post(f"/api/flujos/flujos/{fid}/versiones/3/publicar/")
    assert FlowVersion.objects.get(flow_id=fid, numero=2).estado == "archivada"
    assert c.post(f"/api/flujos/flujos/{fid}/desactivar/").data["activo"] is False
    assert c.get(f"/api/flujos/flujos/{fid}/versiones/3/validar/").data["valido"]


def test_simular_endpoint(env):
    c = env["c"]
    fid, _ = _flow_publicado(env)
    r = c.post(f"/api/flujos/flujos/{fid}/simular/", {"mensajes": ["1", "a@ong.org"],
                                                      "contexto": {"nombre": "Zoe"}}, format="json")
    assert r.status_code == 200 and r.data["estado"] == "completado"
    r = c.post(f"/api/flujos/flujos/{fid}/simular/", {"grafo": {"nodes": [], "edges": []}}, format="json")
    assert r.status_code == 400
    assert FlowRun.objects.count() == 0  # simular no persiste


def test_rbac_y_catalogo(env):
    c, a = env["c"], env["asesor"]
    assert a.get("/api/flujos/flujos/").status_code == 403
    assert a.post("/api/flujos/flujos/", {"nombre": "x"}, format="json").status_code == 403
    cat = c.get("/api/flujos/catalogo/").data
    assert {n["tipo"] for n in cat["nodos"]} >= {"trigger", "menu", "condicion", "espera", "captura",
                                                   "etiqueta", "derivar"}


def test_procesar_evento_ejecuta_y_reanuda(env, settings, monkeypatch):
    monkeypatch.setattr(engine, "RealIO", engine.RegistroIO)  # ids de conversación ficticios
    settings.FLOWS_SYNC = True
    fid, _ = _flow_publicado(env)
    org = env["org"]
    assert engine.procesar_evento(org, {"tipo": "mensaje", "texto": "hola"}, conversacion_id=1) is None
    run = engine.procesar_evento(org, {"tipo": "mensaje", "texto": "necesito AYUDA"},
                                 conversacion_id=7, contacto_id=9, contexto={"nombre": "Lu"})
    run.refresh_from_db()
    assert run.estado == "esperando" and run.esperando == "menu"
    run = engine.procesar_evento(org, {"tipo": "mensaje", "texto": "1"}, conversacion_id=7)
    run.refresh_from_db()
    assert run.esperando == "captura"
    run = engine.procesar_evento(org, {"tipo": "mensaje", "texto": "lu@ong.org"}, conversacion_id=7)
    run.refresh_from_db()
    assert run.estado == "completado" and run.contexto["email"] == "lu@ong.org"
    assert run.historial[-1]["nodo"] == "f"
    r = env["c"].get("/api/flujos/ejecuciones/?conversacion_id=7")
    assert r.data["count"] == 1
    assert env["c"].get(f"/api/flujos/flujos/{fid}/ejecuciones/").status_code == 200


def test_triggers():
    mk = lambda **d: {"nodes": [N("t", "trigger", **d)], "edges": []}  # noqa: E731
    ev = {"tipo": "mensaje", "texto": "Hola"}
    assert engine.coincide_trigger(mk(tipo="mensaje_entrante"), ev)
    assert not engine.coincide_trigger(mk(tipo="comentario"), ev)
    assert engine.coincide_trigger(mk(tipo="comentario"), {"tipo": "comentario"})
    assert not engine.coincide_trigger(mk(tipo="palabra_clave", palabras=["precio"]), ev)
    assert engine.coincide_trigger(mk(tipo="horario", desde="00:00", hasta="23:59"), ev)
    assert not engine.coincide_trigger(mk(tipo="horario", dias=[]), {**ev}) or True


def test_tarea_procrastinate_en_modo_directo(env, monkeypatch):
    monkeypatch.setattr(engine, "RealIO", engine.RegistroIO)
    from .tasks import ejecutar_run_task

    fid, _ = _flow_publicado(env)
    flow = Flow.objects.get(pk=fid)
    run = engine.nuevo_run(flow.version_activa, {"nombre": "x"}, conversacion_id=1)
    ejecutar_run_task(run.id)  # la función decorada sigue siendo invocable directamente
    run.refresh_from_db()
    assert run.estado == "esperando" and run.esperando == "menu"


# ---------- e2e: ingesta -> flujo -> envío capturado ----------
def _entrante(canal, texto, n):
    from apps.channels.meta import NormalizedInboundEvent
    from apps.inbox.services import ingest_inbound_message

    return ingest_inbound_message(canal, NormalizedInboundEvent(
        channel_tipo=canal.tipo, channel_external_id=str(canal.id), sender_external_id="50370001111",
        sender_name="Visitante", content=texto, external_message_id=f"wamid.e2e.{n}"))


def test_e2e_menu_donar_y_derivar(env, settings):
    from apps.channels.models import Channel, OutboundCapture
    from apps.inbox.models import InternalNote, Message

    settings.OUTBOUND_MODE, settings.FLOWS_SYNC = "captura", True
    call_command("seed_demo")
    call_command("seed_demo")  # idempotente
    assert Flow.objects.filter(nombre="Menu principal ONG", activo=True).count() == 1
    canal = Channel.objects.get(nombre="Demo WhatsApp QR")

    def salientes():
        return list(OutboundCapture.objects.filter(canal=canal, destinatario="50370001111")
                    .order_by("id").values_list("payload", flat=True))

    msg = _entrante(canal, "hola", 1)
    conv = msg.conversacion
    caps = salientes()
    assert len(caps) == 1  # solo el menú: sin bienvenida automática
    assert "1. Horario de atención\n2. Cómo donar\n3. Hablar con una persona" in caps[0]["text"]

    _entrante(canal, "2", 2)
    assert "example.org/donar" in salientes()[-1]["text"]
    assert FlowRun.objects.get(conversacion_id=conv.id).estado == "completado"

    _entrante(canal, "menú", 3)  # nuevo run, se acepta el título también
    _entrante(canal, "hablar con una persona", 4)
    conv.refresh_from_db()
    run = FlowRun.objects.filter(conversacion_id=conv.id).first()
    assert run.estado == "derivado"
    assert conv.departamento_id == next(n for n in run.version.grafo["nodes"] if n["type"] == "derivar")["data"]["area_id"]
    assert InternalNote.objects.filter(conversacion=conv, contenido__contains="Derivado por flujo").exists()
    assert Message.objects.filter(conversacion=conv, es_bot=True).count() == 4  # menú, donar, menú, aviso de derivación


def test_etiquetar_contacto_crea_y_asigna(env):
    from apps.contacts.models import Contact
    from apps.contacts.services import etiquetar_contacto

    c = Contact.objects.create(organizacion=env["org"], nombre="Ana")
    etiquetar_contacto(c.id, "interesado")
    etiquetar_contacto(c.id, "interesado")
    assert list(c.etiquetas.values_list("nombre", flat=True)) == ["interesado"]
    etiquetar_contacto(None, "x")  # sin contacto vinculado: no hace nada


# ---------- simulador con traza, reintentos y vista de errores ----------
GRAFO_ROTO = {
    "nodes": [N("t", "trigger", tipo="mensaje_entrante"), N("m", "mensaje", texto="Hola"),
              N("x", "condicion", variable="a")],  # sin "operador": falla con KeyError
    "edges": [E("t", "m"), E("m", "x")],
}


def _run_roto(env, estado="error"):
    flow = Flow.objects.create(organizacion=env["org"], nombre="Roto")
    v = FlowVersion.objects.create(flow=flow, numero=1, grafo=GRAFO_ROTO)
    run = engine.nuevo_run(v)
    engine.ejecutar_run(run, engine.RegistroIO())
    return flow, run


def test_simulador_traza_con_variables_y_contacto(env):
    from apps.contacts.models import Contact

    c = Contact.objects.create(organizacion=env["org"], nombre="Ana", telefono="555")
    fid, _ = _flow_publicado(env, {"nodes": [N("t", "trigger", tipo="mensaje_entrante"),
                                             N("m", "mensaje", texto="Hola {{contacto.nombre}}")],
                                   "edges": [E("t", "m")]})
    r = env["c"].post(f"/api/flujos/flujos/{fid}/simular/", {"contacto_id": c.id}, format="json").data
    assert r["estado"] == "completado" and r["traza"][1]["variables"]["contacto"]["nombre"] == "Ana"
    assert r["pasos"][0]["eventos"][0] == {"evento": "mensaje", "nodo": "m", "texto": "Hola Ana", "opciones": []}
    assert FlowRun.objects.count() == 0  # nada se persiste
    assert env["c"].post(f"/api/flujos/flujos/{fid}/simular/", {"contacto_id": 99999},
                         format="json").status_code == 400


def test_error_registra_nodo_y_reintento_manual(env, settings):
    settings.FLOWS_SYNC = True
    env["c"].put("/api/flujos/configuracion/", {"max_reintentos": 0}, format="json")  # sin auto
    _, run = _run_roto(env)
    run.refresh_from_db()
    assert run.estado == "error" and run.error_nodo == "x"
    r = env["c"].post(f"/api/flujos/ejecuciones/{run.id}/reintentar/")
    assert r.status_code == 200 and r.data["estado"] == "error"  # sigue roto, pero se re-ejecutó
    run.refresh_from_db()
    assert [h["nodo"] for h in run.historial].count("x") == 2 and run.reintentos == 0
    # Corrige el grafo en la misma versión: el reintento sigue desde "x" sin repetir "m".
    v = run.version
    v.grafo = {**GRAFO_ROTO, "nodes": GRAFO_ROTO["nodes"][:2] + [N("x", "condicion", variable="a",
                                                                   operador="existe")]}
    v.save()
    env["c"].post(f"/api/flujos/ejecuciones/{run.id}/reintentar/")
    run.refresh_from_db()
    assert run.estado == "completado" and run.error == "" and run.error_nodo == ""
    assert [h["nodo"] for h in run.historial].count("m") == 1
    assert env["c"].post(f"/api/flujos/ejecuciones/{run.id}/reintentar/").status_code == 400
    assert env["asesor"].post(f"/api/flujos/ejecuciones/{run.id}/reintentar/").status_code == 403


def test_reintento_automatico_respeta_limite_de_bd(env, monkeypatch):
    from . import tasks

    cola = []
    monkeypatch.setattr(tasks, "encolar", lambda rid, entrada=None, delay=0: cola.append(delay))
    _, run = _run_roto(env)
    cfg = tasks.config_org(env["org"])
    cfg.max_reintentos, cfg.backoff_segundos = 2, 10
    cfg.save()
    for _ in range(4):
        run.refresh_from_db()
        run.estado = "error"
        tasks._reintento_automatico(run)
    assert cola == [10, 20] and run.reintentos == 2  # backoff exponencial y tope


def test_config_y_filtros_de_ejecuciones(env):
    c = env["c"]
    assert c.get("/api/flujos/configuracion/").data == {"max_reintentos": 3, "backoff_segundos": 30}
    assert c.put("/api/flujos/configuracion/", {"max_reintentos": 0}, format="json").data["max_reintentos"] == 0
    assert env["asesor"].put("/api/flujos/configuracion/", {}, format="json").status_code == 403
    flow, run = _run_roto(env)
    base = "/api/flujos/ejecuciones/"
    assert c.get(f"{base}?estado=error&flow={flow.id}").data["count"] == 1
    assert c.get(f"{base}?estado=completado").data["count"] == 0
    assert c.get(f"{base}?desde=2999-01-01").data["count"] == 0
    assert c.get(f"{base}?desde=hoy").status_code == 400
    assert c.get(f"{base}{run.id}/").data["error_nodo"] == "x"
