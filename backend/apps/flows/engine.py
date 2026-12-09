"""FlowRunner: motor que avanza una ejecución nodo a nodo.

La salida hacia el mundo (mensajes, etiquetas, derivación) pasa por un objeto `io`
para poder simular sin efectos y desacoplar inbox/contactos.
"""

import importlib
import logging
import re
from datetime import timedelta

from django.utils import timezone

from .models import Flow, FlowRun, FlowVersion

logger = logging.getLogger(__name__)
MAX_PASOS = 100
_VAR = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------- salidas (io) ----------
class RegistroIO:
    """Solo registra los eventos; se usa en simulaciones y con OUTBOUND_MODE=captura."""

    def __init__(self):
        self.eventos: list[dict] = []

    def enviar(self, run, texto, opciones=None):
        self.eventos.append({"evento": "mensaje", "nodo": run.nodo_actual, "texto": texto, "opciones": opciones or []})

    def etiquetar(self, run, etiqueta):
        self.eventos.append({"evento": "etiqueta", "nodo": run.nodo_actual, "etiqueta": etiqueta})

    def derivar(self, run, area_id, mensaje=""):
        self.eventos.append({"evento": "derivar", "nodo": run.nodo_actual, "area_id": area_id, "mensaje": mensaje})


class RealIO(RegistroIO):
    """Llama a inbox/contactos por import perezoso (ellos respetan OUTBOUND_MODE).

    Contrato esperado:
      apps.inbox.services.enviar_mensaje_flujo(conversacion_id, texto, opciones)
      apps.contacts.services.etiquetar_contacto(contacto_id, etiqueta)
      apps.inbox.services.derivar_conversacion(conversacion_id, area_id, mensaje)
    """

    def _llamar(self, modulo, funcion, *args, **kwargs):
        try:
            fn = getattr(importlib.import_module(modulo), funcion)
        except (ImportError, AttributeError):
            logger.warning("Integración %s.%s no disponible.", modulo, funcion)
            return
        fn(*args, **kwargs)

    def enviar(self, run, texto, opciones=None):
        super().enviar(run, texto, opciones)
        self._llamar(
            "apps.inbox.services",
            "enviar_mensaje_flujo",
            run.conversacion_id,
            texto,
            opciones or [],
            organizacion_id=run.flow.organizacion_id,
        )

    def etiquetar(self, run, etiqueta):
        super().etiquetar(run, etiqueta)
        self._llamar(
            "apps.contacts.services",
            "etiquetar_contacto",
            run.contacto_id,
            etiqueta,
            organizacion_id=run.flow.organizacion_id,
        )

    def derivar(self, run, area_id, mensaje=""):
        super().derivar(run, area_id, mensaje)
        self._llamar(
            "apps.inbox.services",
            "derivar_conversacion",
            run.conversacion_id,
            area_id,
            mensaje,
            organizacion_id=run.flow.organizacion_id,
        )


# ---------- utilidades ----------
def _buscar(ctx: dict, ruta: str):
    cur = ctx
    for parte in ruta.split("."):
        if not isinstance(cur, dict) or parte not in cur:
            return None
        cur = cur[parte]
    return cur


def render(texto: str, ctx: dict) -> str:
    return _VAR.sub(lambda m: str(_buscar(ctx, m.group(1)) or ""), texto or "")


def _num(v):
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def evaluar(data: dict, ctx: dict) -> bool:
    actual, esperado, op = _buscar(ctx, data["variable"]), data.get("valor", ""), data["operador"]
    if op == "existe":
        return actual not in (None, "")
    if actual is None:
        return False
    a, e = str(actual).strip().lower(), str(esperado).strip().lower()
    if op == "igual":
        return a == e
    if op == "distinto":
        return a != e
    if op == "contiene":
        return e in a
    na, ne = _num(actual), _num(esperado)
    if na is None or ne is None:
        return False
    return na > ne if op == "mayor" else na < ne


def validar_captura(valor: str, tipo: str) -> bool:
    v = valor.strip()
    if not v:
        return False
    if tipo == "email":
        return bool(_EMAIL.match(v))
    if tipo == "telefono":
        return 7 <= len(re.sub(r"\D", "", v)) <= 15
    if tipo == "numero":
        return _num(v) is not None
    return True


def _guardar(run):
    if getattr(run, "_persist", True):
        run.save()


class _Motor:
    def __init__(self, run: FlowRun, io):
        self.run, self.io = run, io
        g = run.version.grafo
        self.nodos = {n["id"]: n for n in g["nodes"]}
        self.aristas = g.get("edges", [])

    def siguiente(self, nodo_id, handle=None):
        for a in self.aristas:
            if a["source"] == nodo_id and (handle is None or a.get("sourceHandle") == handle):
                return a["target"]
        return None

    def log(self, nodo, detalle=""):
        entrada = {"nodo": nodo["id"], "tipo": nodo["type"], "detalle": detalle,
                   "en": timezone.now().isoformat()}
        if not getattr(self.run, "_persist", True):  # simulación: variables al entrar al nodo
            entrada["variables"] = {k: v for k, v in self.run.contexto.items() if not k.startswith("_")}
        self.run.historial.append(entrada)

    def terminar(self, estado, nodo=None):
        self.run.estado, self.run.esperando, self.run.reanudar_en = estado, "", None
        if estado == FlowRun.Estado.COMPLETADO:
            self.run.nodo_actual = nodo["id"] if nodo else self.run.nodo_actual

    def esperar(self, nodo, tipo):
        self.run.estado, self.run.esperando, self.run.nodo_actual = (
            FlowRun.Estado.ESPERANDO, tipo, nodo["id"])

    def avanzar(self, entrada: str | None):
        run = self.run
        run.estado = FlowRun.Estado.EN_CURSO
        actual = run.nodo_actual
        if run.esperando:  # reanudación: el nodo en espera consume la entrada
            nodo = self.nodos[actual]
            destino = self._reanudar(nodo, entrada)
            if destino is False:  # sigue esperando (reintento)
                return
            run.esperando = ""
        else:
            destino = actual
        for _ in range(MAX_PASOS):
            if not destino:
                return self.terminar(FlowRun.Estado.COMPLETADO)
            run.nodo_actual = destino
            nodo = self.nodos.get(destino)
            if not nodo:
                raise ValueError(f"Nodo inexistente: {destino}")
            destino = self._ejecutar(nodo)
            if run.estado in (FlowRun.Estado.ESPERANDO, FlowRun.Estado.DERIVADO):
                return
        raise ValueError(f"El flujo superó {MAX_PASOS} pasos (posible bucle).")

    # --- nodos ---
    def _ejecutar(self, nodo):
        d, run, tipo = nodo.get("data") or {}, self.run, nodo["type"]
        ctx = run.contexto
        self.log(nodo)
        if tipo == "trigger":
            return self.siguiente(nodo["id"])
        if tipo == "mensaje":
            self.io.enviar(run, render(d["texto"], ctx))
            return self.siguiente(nodo["id"])
        if tipo == "menu":
            ctx["_reintentos"] = 0
            self._mostrar_menu(nodo)
            return None
        if tipo == "captura":
            ctx["_reintentos"] = 0
            self.io.enviar(run, render(d["pregunta"], ctx))
            self.esperar(nodo, "captura")
            return None
        if tipo == "condicion":
            return self.siguiente(nodo["id"], "si" if evaluar(d, ctx) else "no")
        if tipo == "etiqueta":
            self.io.etiquetar(run, render(d["etiqueta"], ctx))
            return self.siguiente(nodo["id"])
        if tipo == "espera":
            seg = int(d.get("segundos", 0)) + 60 * int(d.get("minutos", 0))
            run.reanudar_en = timezone.now() + timedelta(seconds=seg)
            self.esperar(nodo, "espera")
            return None
        if tipo == "derivar":
            self.io.derivar(run, d["area_id"], render(d.get("mensaje", ""), ctx))
            self.terminar(FlowRun.Estado.DERIVADO)
            return None
        raise ValueError(f"Tipo de nodo no soportado: {tipo}")

    def _mostrar_menu(self, nodo):
        d = nodo["data"]
        self.io.enviar(self.run, render(d["texto"], self.run.contexto), d["opciones"])
        self.esperar(nodo, "menu")

    def _reanudar(self, nodo, entrada):
        d, run, ctx = nodo.get("data") or {}, self.run, self.run.contexto
        if run.esperando == "espera":
            return self.siguiente(nodo["id"])
        texto = (entrada or "").strip()
        if run.esperando == "captura":
            if validar_captura(texto, d.get("validacion", "texto")):
                ctx[d["variable"]] = texto
                return self.siguiente(nodo["id"])
            return self._reintentar(nodo, d.get("mensaje_error", "Dato no válido, intenta de nuevo."),
                                    lambda: self.io.enviar(run, d.get("mensaje_error",
                                                                      "Dato no válido, intenta de nuevo.")))
        # menú: acepta número (1..n), id o título
        ops = d["opciones"]
        elegida = None
        if texto.isdigit() and 1 <= int(texto) <= len(ops):
            elegida = ops[int(texto) - 1]
        else:
            elegida = next((o for o in ops if texto.lower() in (str(o["id"]).lower(),
                                                                  str(o["titulo"]).lower())), None)
        if elegida:
            ctx["opcion_menu"] = elegida["id"]
            return self.siguiente(nodo["id"], elegida["id"])
        return self._reintentar(nodo, "", lambda: self._mostrar_menu(nodo), es_menu=True)

    def _reintentar(self, nodo, _msg, reenviar, es_menu=False):
        ctx = self.run.contexto
        ctx["_reintentos"] = ctx.get("_reintentos", 0) + 1
        if ctx["_reintentos"] <= int((nodo.get("data") or {}).get("reintentos", 2)):
            reenviar()
            self.esperar(nodo, "menu" if es_menu else "captura")
            return False
        self.run.esperando = ""
        return self.siguiente(nodo["id"], "sin_respuesta") if es_menu else None


# ---------- API ----------
def ejecutar_run(run: FlowRun, io=None, entrada: str | None = None) -> FlowRun:
    """Avanza la ejecución hasta que termine o quede esperando una respuesta."""
    io = io or RealIO()
    try:
        _Motor(run, io).avanzar(entrada)
        run.error = run.error_nodo = ""
    except Exception as exc:  # noqa: BLE001 - el error se registra en la ejecución
        logger.exception("Error en flujo %s", run.flow_id)
        run.estado, run.error, run.esperando = FlowRun.Estado.ERROR, str(exc)[:300], ""
        run.error_nodo = run.nodo_actual
    _guardar(run)
    return run


def nuevo_run(version: FlowVersion, contexto=None, *, contacto_id=None, conversacion_id=None,
              persistir=True) -> FlowRun:
    g = version.grafo
    trigger = next(n for n in g["nodes"] if n["type"] == "trigger")
    run = FlowRun(flow=version.flow, version=version, contexto=dict(contexto or {}),
                  contacto_id=contacto_id, conversacion_id=conversacion_id,
                  nodo_actual=trigger["id"], historial=[])
    run._persist = persistir
    _guardar(run)
    return run


def simular(version_grafo: dict, mensajes: list[str], contexto=None, flow=None) -> dict:
    """Ejecuta el grafo en memoria. Las esperas se saltan; no se envía ni guarda nada."""
    v = FlowVersion(flow=flow or Flow(nombre="simulación"), numero=0, grafo=version_grafo)
    io = RegistroIO()
    run = nuevo_run(v, contexto, persistir=False)
    pasos = []
    entradas = [None] + list(mensajes)
    for entrada in entradas:
        n0 = len(io.eventos)
        ejecutar_run(run, io, entrada)
        while run.estado == FlowRun.Estado.ESPERANDO and run.esperando == "espera":
            io.eventos.append({"evento": "espera_omitida"})
            ejecutar_run(run, io, None)
        pasos.append({"entrada": entrada, "eventos": io.eventos[n0:], "estado": run.estado,
                      "nodo_actual": run.nodo_actual})
        if run.estado in (FlowRun.Estado.COMPLETADO, FlowRun.Estado.DERIVADO, FlowRun.Estado.ERROR):
            break
    return {"estado": run.estado, "error": run.error, "pasos": pasos,
            "variables": {k: v for k, v in run.contexto.items() if not k.startswith("_")},
            "recorrido": [h["nodo"] for h in run.historial], "traza": run.historial}


# ---------- disparadores ----------
def _en_horario(cfg: dict, ahora) -> bool:
    ahora = timezone.localtime(ahora)
    dias = cfg.get("dias")
    if dias and ahora.weekday() not in dias:
        return False
    return cfg.get("desde", "00:00") <= ahora.strftime("%H:%M") <= cfg.get("hasta", "23:59")


def coincide_trigger(grafo: dict, evento: dict) -> bool:
    """evento: {"tipo": "mensaje"|"comentario", "texto": str, "en": datetime|None}"""
    t = next((n for n in grafo.get("nodes", []) if n.get("type") == "trigger"), None)
    if not t:
        return False
    d, texto = t.get("data", {}), (evento.get("texto") or "").lower()
    kind = d.get("tipo")
    if kind == "mensaje_entrante":
        return evento.get("tipo") == "mensaje"
    if kind == "palabra_clave":
        return evento.get("tipo") == "mensaje" and any(p.lower() in texto for p in d["palabras"])
    if kind == "comentario":
        return evento.get("tipo") == "comentario"
    if kind == "horario":
        return evento.get("tipo") == "mensaje" and _en_horario(d, evento.get("en") or timezone.now())
    return False


def procesar_evento(org, evento: dict, *, contacto_id=None, conversacion_id=None, contexto=None):
    """Punto de entrada para inbox: reanuda la ejecución en espera o inicia el flujo que coincida.

    Devuelve el FlowRun afectado (o None) y deja la ejecución en cola vía tasks.encolar.
    """
    if not org or not getattr(org, "activo", True):
        return None
    from .tasks import encolar

    if conversacion_id:
        run = FlowRun.objects.filter(
            flow__organizacion=org, conversacion_id=conversacion_id,
            estado=FlowRun.Estado.ESPERANDO, esperando__in=["menu", "captura"],
        ).first()
        if run:
            encolar(run.id, evento.get("texto", ""))
            return run
    for flow in Flow.objects.filter(organizacion=org, activo=True,
                                    version_activa__isnull=False).select_related("version_activa"):
        if coincide_trigger(flow.version_activa.grafo, evento):
            run = nuevo_run(flow.version_activa, contexto, contacto_id=contacto_id,
                            conversacion_id=conversacion_id)
            encolar(run.id)
            return run
    return None
