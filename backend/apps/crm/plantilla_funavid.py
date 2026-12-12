"""Plantilla de tableros y campos para la operación de FUNAVID.

Donaciones, convenios, proyectos y voluntariado se gestionan como tableros
configurables (no como módulos contables): cada caso queda unido al contacto y
a la organización aliada, y los datos propios de cada gestión viven en
``Case.datos_extra``. Todo se crea con ``get_or_create`` para que el comando
pueda ejecutarse varias veces sin duplicar nada.
"""

from apps.contacts.models import CustomFieldDefinition
from apps.core.models import Organization
from apps.crm.bootstrap import sembrar_tablero_base
from apps.crm.models import Board, BoardStage

# (nombre, color, sla_horas, es_inicial, es_cierre_exitoso, es_cierre_descartado)
TABLEROS_FUNAVID = [
    {
        "nombre": "Donaciones Navidad 2026",
        "descripcion": (
            "Solicitudes y aportes de la campaña de Navidad. Datos del caso: tipo "
            "(dinero/especie/servicio/espacio/trabajo), valor_o_cantidad, campana, "
            "destino, enlace_soporte, agradecimiento_pendiente."
        ),
        "icono": "gift",
        "color": "#dc2626",
        "etapas": [
            ("Solicitada", "#64748b", 72, True, False, False),
            ("Respondida", "#2563eb", 72, False, False, False),
            ("Comprometida", "#7c3aed", 120, False, False, False),
            ("Recibida", "#0d9488", 48, False, False, False),
            ("Soporte archivado", "#0891b2", 48, False, False, False),
            ("Agradecida", "#10b981", None, False, True, False),
            ("No aplica / Rechazada", "#ef4444", None, False, False, True),
        ],
    },
    {
        "nombre": "Convenios y alianzas",
        "descripcion": "Ciclo de una alianza institucional, desde el prospecto hasta la renovación.",
        "icono": "handshake",
        "color": "#2563eb",
        "etapas": [
            ("Prospecto", "#64748b", 168, True, False, False),
            ("Contactado", "#2563eb", 120, False, False, False),
            ("Reunión", "#7c3aed", 120, False, False, False),
            ("Propuesta", "#9333ea", 168, False, False, False),
            ("Negociación", "#f59e0b", 168, False, False, False),
            ("Convenio firmado", "#10b981", None, False, True, False),
            ("Seguimiento", "#0d9488", 720, False, False, False),
            ("Renovación", "#0891b2", 720, False, False, False),
            ("Descartado", "#ef4444", None, False, False, True),
        ],
    },
    {
        "nombre": "Proyectos y convocatorias",
        "descripcion": "Convocatorias de cooperación: elegibilidad, preparación, presentación y resultado.",
        "icono": "briefcase",
        "color": "#9333ea",
        "etapas": [
            ("Identificada", "#64748b", 72, True, False, False),
            ("Elegible", "#2563eb", 120, False, False, False),
            ("En preparación", "#7c3aed", 168, False, False, False),
            ("Presentada", "#f59e0b", None, False, False, False),
            ("Aprobada", "#10b981", None, False, True, False),
            ("Rechazada / No elegible", "#ef4444", None, False, False, True),
        ],
    },
    {
        "nombre": "Voluntariado",
        "descripcion": "Personas interesadas en apoyar como voluntarias.",
        "icono": "users",
        "color": "#0d9488",
        "etapas": [
            ("Interesado", "#64748b", 48, True, False, False),
            ("Contactado", "#2563eb", 72, False, False, False),
            ("Inducción", "#7c3aed", 168, False, False, False),
            ("Activo", "#10b981", None, False, True, False),
            ("No continúa", "#ef4444", None, False, False, True),
        ],
    },
]

# Trazabilidad de la prospección (fuente, fecha y estado por registro), según el anexo del reto.
CAMPOS_VERIFICACION_ALIADOS = [
    ("nit", "NIT", CustomFieldDefinition.TipoDato.TEXTO, [], 0),
    ("sector", "Sector / actividad", CustomFieldDefinition.TipoDato.TEXTO, [], 1),
    ("municipio", "Municipio", CustomFieldDefinition.TipoDato.TEXTO, [], 2),
    (
        "fuente_verificacion",
        "Fuente de verificación",
        CustomFieldDefinition.TipoDato.SELECCION,
        ["RUES", "Sitio web oficial", "Otra fuente pública", "Referido por FUNAVID"],
        3,
    ),
    ("fecha_verificacion", "Fecha de verificación", CustomFieldDefinition.TipoDato.FECHA, [], 4),
    (
        "estado_verificacion",
        "Estado de verificación",
        CustomFieldDefinition.TipoDato.SELECCION,
        ["Verificado", "Por verificar", "Descartado"],
        5,
    ),
    ("motivo_descarte", "Motivo de descarte", CustomFieldDefinition.TipoDato.TEXTO, [], 6),
    ("evidencia_url", "Enlace a la evidencia", CustomFieldDefinition.TipoDato.URL, [], 7),
]


def sembrar_plantilla_funavid(org: Organization) -> dict:
    """Crea (o completa) los tableros y campos de FUNAVID. Devuelve lo que se creó."""
    sembrar_tablero_base(org)  # tipos de actividad (Llamada, Reunión, Seguimiento...)
    creado = {"tableros": 0, "etapas": 0, "campos": 0}

    for spec in TABLEROS_FUNAVID:
        board, nuevo = Board.objects.get_or_create(
            organizacion=org,
            nombre=spec["nombre"],
            defaults={
                "descripcion": spec["descripcion"][:255],
                "icono": spec["icono"],
                "color": spec["color"],
            },
        )
        creado["tableros"] += int(nuevo)
        for orden, (nombre, color, sla, ini, exito, desc) in enumerate(spec["etapas"]):
            _, nueva = BoardStage.objects.get_or_create(
                tablero=board,
                nombre=nombre,
                defaults={
                    "color": color,
                    "orden": orden,
                    "es_inicial": ini,
                    "es_cierre_exitoso": exito,
                    "es_cierre_descartado": desc,
                    "sla_horas": sla,
                },
            )
            creado["etapas"] += int(nueva)

    # En la organización aliada y también en el contacto: el importador de contactos
    # solo lee campos del contacto, así la plantilla CSV de prospección trae su trazabilidad.
    for entidad in (
        CustomFieldDefinition.Entidad.ORGANIZACION_ALIADA,
        CustomFieldDefinition.Entidad.CONTACTO,
    ):
        for clave, etiqueta, tipo, opciones, orden in CAMPOS_VERIFICACION_ALIADOS:
            _, nuevo = CustomFieldDefinition.objects.get_or_create(
                organizacion=org,
                entidad=entidad,
                clave=clave,
                defaults={"etiqueta": etiqueta, "tipo": tipo, "opciones": opciones, "orden": orden},
            )
            creado["campos"] += int(nuevo)

    return creado
