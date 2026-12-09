"""Validación y catálogo del grafo de flujos (formato @xyflow: nodes/edges)."""

TIPOS_NODO = {
    "trigger": {"nombre": "Disparador", "handles": [], "requeridos": ["tipo"]},
    "mensaje": {"nombre": "Mensaje", "handles": [], "requeridos": ["texto"]},
    "menu": {"nombre": "Menú", "handles": ["<id de opción>", "sin_respuesta"],
             "requeridos": ["texto", "opciones"]},
    "condicion": {"nombre": "Condición", "handles": ["si", "no"],
                  "requeridos": ["variable", "operador"]},
    "espera": {"nombre": "Espera", "handles": [], "requeridos": []},
    "captura": {"nombre": "Captura de datos", "handles": [], "requeridos": ["variable", "pregunta"]},
    "etiqueta": {"nombre": "Etiqueta", "handles": [], "requeridos": ["etiqueta"]},
    "derivar": {"nombre": "Derivar a área", "handles": [], "requeridos": ["area_id"]},
}
TIPOS_TRIGGER = ["mensaje_entrante", "palabra_clave", "comentario", "horario"]
OPERADORES = ["igual", "distinto", "contiene", "existe", "mayor", "menor"]
VALIDACIONES = ["texto", "email", "telefono", "numero"]


def catalogo() -> dict:
    from .models import FlowRun

    return {"estados_ejecucion": [{"valor": v, "etiqueta": e} for v, e in FlowRun.Estado.choices],
            "nodos": [{"tipo": t, **v} for t, v in TIPOS_NODO.items()],
            "triggers": TIPOS_TRIGGER, "operadores": OPERADORES, "validaciones_captura": VALIDACIONES}


def validar_grafo(grafo, *, organizacion_id: int | None = None) -> list[str]:
    """Devuelve la lista de errores en español; vacía si el grafo es ejecutable."""
    if not isinstance(grafo, dict):
        return ["El grafo debe ser un objeto con 'nodes' y 'edges'."]
    nodos, aristas = grafo.get("nodes"), grafo.get("edges", [])
    if not isinstance(nodos, list) or not isinstance(aristas, list):
        return ["El grafo debe incluir las listas 'nodes' y 'edges'."]
    errores, ids = [], set()
    areas_validas: set[int] | None = None
    if organizacion_id is not None:
        from apps.core.models import Department

        areas_validas = set(
            Department.objects.unscoped()
            .filter(organizacion_id=organizacion_id)
            .values_list("id", flat=True)
        )
    for n in nodos:
        if not isinstance(n, dict) or not n.get("id"):
            errores.append("Todo nodo necesita un 'id'.")
            continue
        if n["id"] in ids:
            errores.append(f"Nodo duplicado: {n['id']}.")
        ids.add(n["id"])
        tipo, data = n.get("type"), n.get("data") or {}
        if tipo not in TIPOS_NODO:
            errores.append(f"Nodo {n['id']}: tipo desconocido '{tipo}'.")
            continue
        for campo in TIPOS_NODO[tipo]["requeridos"]:
            if data.get(campo) in (None, "", []):
                errores.append(f"Nodo {n['id']} ({tipo}): falta '{campo}'.")
        if tipo == "trigger" and data.get("tipo") not in TIPOS_TRIGGER:
            errores.append(f"Nodo {n['id']}: tipo de disparador inválido.")
        if tipo == "trigger" and data.get("tipo") == "palabra_clave" and not data.get("palabras"):
            errores.append(f"Nodo {n['id']}: indica al menos una palabra clave.")
        if tipo == "condicion" and data.get("operador") not in OPERADORES:
            errores.append(f"Nodo {n['id']}: operador inválido.")
        if tipo == "captura" and data.get("validacion", "texto") not in VALIDACIONES:
            errores.append(f"Nodo {n['id']}: validación inválida.")
        if tipo == "menu":
            ops = data.get("opciones") or []
            if not all(isinstance(o, dict) and o.get("id") and o.get("titulo") for o in ops):
                errores.append(f"Nodo {n['id']}: cada opción necesita 'id' y 'titulo'.")
        if tipo == "derivar" and areas_validas is not None and data.get("area_id") not in (None, ""):
            try:
                area_id_int = int(data["area_id"])
            except (TypeError, ValueError):
                errores.append(f"Nodo {n['id']}: 'area_id' inválido.")
            else:
                if area_id_int not in areas_validas:
                    errores.append(
                        f"Nodo {n['id']}: el área indicada no pertenece a tu organización."
                    )
    if sum(1 for n in nodos if isinstance(n, dict) and n.get("type") == "trigger") != 1:
        errores.append("El flujo debe tener exactamente un disparador.")
    for a in aristas:
        if not isinstance(a, dict) or a.get("source") not in ids or a.get("target") not in ids:
            errores.append(f"Conexión inválida: {a.get('id') if isinstance(a, dict) else a}.")
    return errores
