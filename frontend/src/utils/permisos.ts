/**
 * Catálogo central de permisos del frontend (modulo:entidad:accion).
 * Validado automáticamente contra `backend/apps/core/permissions_catalog.py`
 * mediante `bun run check:permisos`.
 */
export const PERMISOS = {
  core: {
    marca: {
      ver: "core:marca:ver",
      editar: "core:marca:editar",
    },
    usuario: {
      ver: "core:usuario:ver",
      crear: "core:usuario:crear",
      editar: "core:usuario:editar",
      eliminar: "core:usuario:eliminar",
    },
    rol: {
      ver: "core:rol:ver",
      crear: "core:rol:crear",
      editar: "core:rol:editar",
      eliminar: "core:rol:eliminar",
    },
    departamento: {
      ver: "core:departamento:ver",
      crear: "core:departamento:crear",
      editar: "core:departamento:editar",
      eliminar: "core:departamento:eliminar",
    },
    auditoria: {
      ver: "core:auditoria:ver",
    },
    respaldo: {
      ver: "core:respaldo:ver",
    },
  },
  canales: {
    canal: {
      ver: "canales:canal:ver",
      gestionar: "canales:canal:gestionar",
    },
    correo: {
      ver: "canales:correo:ver",
      gestionar: "canales:correo:gestionar",
    },
  },
  inbox: {
    conversacion: {
      ver: "inbox:conversacion:ver",
      verTodas: "inbox:conversacion:ver_todas",
      responder: "inbox:conversacion:responder",
      asignar: "inbox:conversacion:asignar",
    },
  },
  contactos: {
    contacto: {
      ver: "contactos:contacto:ver",
      crear: "contactos:contacto:crear",
      editar: "contactos:contacto:editar",
      eliminar: "contactos:contacto:eliminar",
      exportar: "contactos:contacto:exportar",
      fusionar: "contactos:contacto:fusionar",
    },
    habeasData: {
      ver: "contactos:habeas_data:ver",
      gestionar: "contactos:habeas_data:gestionar",
    },
  },
  seguimiento: {
    caso: {
      ver: "seguimiento:caso:ver",
      crear: "seguimiento:caso:crear",
      editar: "seguimiento:caso:editar",
      eliminar: "seguimiento:caso:eliminar",
    },
  },
  campanas: {
    campana: {
      ver: "campanas:campana:ver",
      gestionar: "campanas:campana:gestionar",
    },
  },
  social: {
    comentario: {
      ver: "social:comentario:ver",
      moderar: "social:comentario:moderar",
    },
    regla: {
      ver: "social:regla:ver",
      gestionar: "social:regla:gestionar",
    },
    publicacion: {
      ver: "social:publicacion:ver",
      gestionar: "social:publicacion:gestionar",
    },
  },
  reportes: {
    tablero: {
      ver: "reportes:tablero:ver",
    },
  },
  importacion: {
    datos: {
      importar: "importacion:datos:importar",
    },
  },
  flujos: {
    flujo: {
      ver: "flujos:flujo:ver",
      gestionar: "flujos:flujo:gestionar",
    },
  },
  ia: {
    proveedor: {
      ver: "ia:proveedor:ver",
      gestionar: "ia:proveedor:gestionar",
    },
    conocimiento: {
      ver: "ia:conocimiento:ver",
      gestionar: "ia:conocimiento:gestionar",
    },
    copiloto: {
      usar: "ia:copiloto:usar",
    },
    reporte: {
      generar: "ia:reporte:generar",
    },
  },
  plataforma: {
    organizacion: {
      ver: "plataforma:organizacion:ver",
      gestionar: "plataforma:organizacion:gestionar",
    },
  },
} as const;

/**
 * Solo el administrador de plataforma tiene permisos `plataforma:*` en su lista de permisos.
 * No usar `hasPermission`: un superusuario de organización devuelve `true` para cualquier código.
 */
export function esAdminPlataforma(permisos?: readonly string[] | null): boolean {
  return !!permisos?.includes(PERMISOS.plataforma.organizacion.ver);
}
