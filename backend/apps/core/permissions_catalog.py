"""Catálogo central de permisos (modulo:entidad:accion).

Es la fuente única de verdad en backend. El comando `python manage.py seed_permisos`
sincroniza estos códigos en PostgreSQL y `frontend/scripts/permisos.check.ts` valida
que todo código usado en el frontend exista aquí.
"""

PERMISOS_CATALOGO: list[tuple[str, str]] = [
    # Núcleo, marca, usuarios y seguridad
    ("core:marca:ver", "Ver configuración de identidad y marca de la organización"),
    ("core:marca:editar", "Editar nombre, logos, colores y datos de la organización"),
    ("core:usuario:ver", "Ver listado y detalle de usuarios del equipo"),
    ("core:usuario:crear", "Crear nuevos usuarios del equipo"),
    ("core:usuario:editar", "Editar usuarios y asignaciones de rol/área"),
    ("core:usuario:eliminar", "Desactivar o eliminar usuarios del equipo"),
    ("core:rol:ver", "Ver roles y permisos del sistema"),
    ("core:rol:crear", "Crear roles personalizados"),
    ("core:rol:editar", "Editar roles y sus permisos"),
    ("core:rol:eliminar", "Eliminar roles personalizados"),
    ("core:departamento:ver", "Ver áreas o departamentos de comunicación"),
    ("core:departamento:crear", "Crear áreas o departamentos"),
    ("core:departamento:editar", "Editar áreas o departamentos"),
    ("core:departamento:eliminar", "Eliminar áreas o departamentos"),
    ("core:auditoria:ver", "Ver bitácora de auditoría y eventos de seguridad"),
    # Canales Meta & WhatsApp (Fase 2)
    ("canales:canal:ver", "Ver canales conectados (WhatsApp Oficial, QR, IG, FB, WebChat)"),
    ("canales:canal:gestionar", "Conectar, configurar y desconectar canales de comunicación"),
    # Bandeja omnicanal (Fase 2)
    ("inbox:conversacion:ver", "Ver conversaciones asignadas en la bandeja omnicanal"),
    ("inbox:conversacion:ver_todas", "Ver conversaciones de todos los asesores y áreas"),
    ("inbox:conversacion:responder", "Enviar mensajes y notas internas en conversaciones"),
    ("inbox:conversacion:asignar", "Asignar o transferir conversaciones entre asesores y áreas"),
    # Contactos y organizaciones aliadas (Fase 3)
    ("contactos:contacto:ver", "Ver directorio de contactos y organizaciones aliadas"),
    ("contactos:contacto:crear", "Crear contactos y organizaciones aliadas"),
    ("contactos:contacto:editar", "Editar contactos, etiquetas y autorizaciones de datos"),
    ("contactos:contacto:eliminar", "Eliminar o archivar contactos"),
    ("contactos:contacto:exportar", "Importar y exportar contactos en Excel/CSV"),
    # Seguimiento de casos y actividades (Fase 3)
    ("seguimiento:caso:ver", "Ver tablero de seguimiento de solicitudes y casos"),
    ("seguimiento:caso:crear", "Crear casos o solicitudes en el tablero"),
    ("seguimiento:caso:editar", "Mover etapas, programar actividades y actualizar casos"),
    ("seguimiento:caso:eliminar", "Eliminar casos o solicitudes"),
    # Campañas y plantillas (Fase 4)
    ("campanas:campana:ver", "Ver campañas informativas y plantillas Meta"),
    ("campanas:campana:gestionar", "Crear, programar y lanzar campañas informativas"),
    ("reportes:tablero:ver", "Ver reportes ejecutivos, SLA y satisfacción"),
    # Flujos de comunicación e IA configurable (Fase 5)
    ("flujos:flujo:ver", "Ver flujos de comunicación automatizados"),
    ("flujos:flujo:gestionar", "Crear, editar, versionar y activar flujos de comunicación"),
    ("ia:proveedor:ver", "Ver configuración de proveedores de IA y consumo"),
    ("ia:proveedor:gestionar", "Configurar API keys, modelos, prompts y límites de gasto de IA"),
    ("ia:conocimiento:ver", "Ver y consultar la base de conocimiento (RAG)"),
    ("ia:conocimiento:gestionar", "Crear, editar, indexar y eliminar documentos de conocimiento"),
    # Canales (captura) e Inbox (respuestas rápidas / SLA / ACD)
    ("canales:captura:ver", "Ver registro de mensajes salientes capturados en modo seguro"),
    ("inbox:respuesta_rapida:gestionar", "Crear, editar y eliminar respuestas rápidas de la bandeja"),
    ("importacion:datos:importar", "Importar contactos, embudos y reglas desde archivos CSV/Excel"),
    ("inbox:sla:gestionar", "Configurar políticas SLA y reglas de asignación automática ACD"),
    ("ia:copiloto:usar", "Usar el copiloto de IA en la bandeja: sugerencias de respuesta y resúmenes"),
    ("contactos:contacto:fusionar", "Revisar duplicados y fusionar contactos"),
    ("ia:reporte:generar", "Generar reportes de IA por canal bajo demanda"),
    ("social:comentario:ver", "Ver comentarios de Facebook e Instagram"),
    ("social:comentario:moderar", "Ocultar, eliminar y responder comentarios de redes sociales"),
    ("social:regla:ver", "Ver reglas de respuesta automática y Comment-to-DM"),
    ("social:regla:gestionar", "Crear y editar reglas de respuesta automática y Comment-to-DM"),
    ("social:publicacion:ver", "Ver el calendario de contenido de redes sociales"),
    ("social:publicacion:gestionar", "Programar, editar, cancelar y publicar contenido en redes sociales"),
    # Canal de Correo Electrónico (Fase 6)
    ("canales:correo:ver", "Ver configuración de cuentas y plantillas de correo electrónico"),
    ("canales:correo:gestionar", "Configurar cuentas de correo, OAuth, pruebas de conexión y plantillas"),
    # Respaldos y Habeas Data completo (Fases 6 y 7)
    ("core:respaldo:ver", "Ver estado de respaldos de base de datos y archivos multimedia"),
    ("contactos:habeas_data:ver", "Ver bandeja de solicitudes de Habeas Data (exportación, eliminación, anonimización)"),
    ("contactos:habeas_data:gestionar", "Crear, aprobar, rechazar y ejecutar solicitudes de Habeas Data"),
    ("core:organizacion:exportar", "Exportar los datos de la organización (contactos, conversaciones y mensajes) a ZIP de CSV"),
    # Administración de plataforma (solo es_admin_plataforma)
    ("plataforma:organizacion:ver", "Ver organizaciones de la plataforma, sus dominios y métricas"),
    ("plataforma:organizacion:gestionar", "Crear, editar, suspender organizaciones, gestionar dominios y entrar como soporte"),
]

AREAS_BASE: list[tuple[str, str, str]] = [
    ("Comunicaciones", "Gestión de redes sociales, difusión y campañas informativas", "#0d9488"),
    ("Atención Comunitaria", "Respuesta directa a consultas por WhatsApp, Instagram y Facebook", "#2563eb"),
    ("Programas y Voluntariado", "Orientación sobre actividades, talleres y voluntariado", "#7c3aed"),
]

ROLES_BASE: dict[str, dict] = {
    "Administrador": {
        "descripcion": "Acceso completo a todos los módulos, identidad de marca, canales, seguridad e IA.",
        "permisos": [
            codigo
            for codigo, _ in PERMISOS_CATALOGO
            if codigo != "core:respaldo:ver" and not codigo.startswith("plataforma:")
        ],
    },
    "Coordinador de Comunicación": {
        "descripcion": "Supervisión de bandeja completa, canales, campañas, flujos, reportes y gestión de áreas.",
        "permisos": [
            "core:marca:ver",
            "core:usuario:ver",
            "core:departamento:ver",
            "core:departamento:crear",
            "core:departamento:editar",
            "canales:canal:ver",
            "canales:canal:gestionar",
            "canales:correo:ver",
            "canales:correo:gestionar",
            "inbox:conversacion:ver",
            "inbox:conversacion:ver_todas",
            "inbox:conversacion:responder",
            "inbox:conversacion:asignar",
            "contactos:contacto:ver",
            "contactos:contacto:crear",
            "contactos:contacto:editar",
            "contactos:contacto:exportar",
            "seguimiento:caso:ver",
            "seguimiento:caso:crear",
            "seguimiento:caso:editar",
            "campanas:campana:ver",
            "campanas:campana:gestionar",
            "reportes:tablero:ver",
            "flujos:flujo:ver",
            "flujos:flujo:gestionar",
            "ia:proveedor:ver",
            "ia:copiloto:usar",
            "contactos:contacto:fusionar",
            "social:comentario:ver",
            "social:comentario:moderar",
            "social:regla:ver",
            "social:regla:gestionar",
            "social:publicacion:ver",
            "social:publicacion:gestionar",
        ],
    },
    "Asesor de Atención": {
        "descripcion": "Atención diaria en bandeja omnicanal, gestión de contactos y seguimiento de casos asignados.",
        "permisos": [
            "core:marca:ver",
            "core:departamento:ver",
            "canales:canal:ver",
            "canales:correo:ver",
            "inbox:conversacion:ver",
            "inbox:conversacion:responder",
            "ia:copiloto:usar",
            "contactos:contacto:ver",
            "contactos:contacto:crear",
            "contactos:contacto:editar",
            "seguimiento:caso:ver",
            "seguimiento:caso:crear",
            "seguimiento:caso:editar",
        ],
    },
    "Dirección Ejecutiva": {
        "descripcion": "Visualización ejecutiva de reportes, métricas de atención, satisfacción y tableros.",
        "permisos": [
            "core:marca:ver",
            "core:departamento:ver",
            "inbox:conversacion:ver",
            "inbox:conversacion:ver_todas",
            "contactos:contacto:ver",
            "seguimiento:caso:ver",
            "campanas:campana:ver",
            "reportes:tablero:ver",
            "ia:proveedor:ver",
        ],
    },
}
