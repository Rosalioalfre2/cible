import type {
  CustomFieldEntidad,
  CustomFieldTipo,
  HabeasDataEstado,
  HabeasDataRequestEstado,
  HabeasDataRequestTipo,
} from "./types";

export const HABEAS_DATA_META: Record<
  HabeasDataEstado,
  { label: string; color: "warning" | "success" | "error"; description: string }
> = {
  pendiente: {
    label: "Pendiente",
    color: "warning",
    description: "Sin consentimiento confirmado",
  },
  opt_in: {
    label: "Autorizado (Opt-In)",
    color: "success",
    description: "Autorizó tratamiento de datos",
  },
  opt_out: {
    label: "Revocado (Opt-Out)",
    color: "error",
    description: "Solicitó no recibir comunicaciones",
  },
};

export const CUSTOM_FIELD_TIPO_LABELS: Record<CustomFieldTipo, string> = {
  texto: "Texto",
  numero: "Número",
  fecha: "Fecha (dd/mm/yyyy)",
  booleano: "Sí / No",
  seleccion: "Lista de opciones",
  correo: "Correo",
  telefono: "Teléfono",
  url: "URL",
};

export const ENTIDAD_LABELS: Record<CustomFieldEntidad, string> = {
  contacto: "Contacto",
  organizacion_aliada: "Organización Aliada",
};

export const HABEAS_CANALES = [
  { value: "manual", label: "Registro manual" },
  { value: "whatsapp", label: "WhatsApp" },
  { value: "instagram", label: "Instagram" },
  { value: "messenger", label: "Facebook Messenger" },
  { value: "webchat", label: "Chat Web" },
  { value: "correo", label: "Correo electrónico" },
  { value: "importacion", label: "Importación" },
] as const;

export const HABEAS_REQUEST_TIPO_META: Record<
  HabeasDataRequestTipo,
  { label: string; color: "info" | "warning" | "error"; description: string }
> = {
  exportar: {
    label: "Exportar datos",
    color: "info",
    description: "Portabilidad completa (contacto, conversaciones y consentimientos)",
  },
  anonimizar: {
    label: "Anonimizar",
    color: "warning",
    description: "Elimina datos personales conservando estadísticas de casos",
  },
  eliminar: {
    label: "Eliminar definitivamente",
    color: "error",
    description: "Supresión total del contacto, conversaciones y casos vinculados",
  },
};

export const HABEAS_REQUEST_ESTADO_META: Record<
  HabeasDataRequestEstado,
  { label: string; color: "warning" | "info" | "success" | "error" | "default" }
> = {
  pendiente: { label: "Pendiente", color: "warning" },
  aprobada: { label: "Aprobada", color: "info" },
  completada: { label: "Completada", color: "success" },
  rechazada: { label: "Rechazada", color: "error" },
  cancelada: { label: "Cancelada", color: "default" },
};

export const HABEAS_SEMAFORO_META: Record<
  string,
  { label: string; color: "error" | "warning" | "success" | "default" }
> = {
  vencida: { label: "Vencida", color: "error" },
  por_vencer: { label: "Por vencer", color: "warning" },
  en_tiempo: { label: "En tiempo", color: "success" },
  cerrada: { label: "Cerrada", color: "default" },
};
