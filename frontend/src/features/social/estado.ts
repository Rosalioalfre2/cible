import type { Comentario, Publicacion } from "./api";

type Color = "default" | "success" | "warning" | "error" | "info";

export const ESTADO_COMENTARIO: Record<Comentario["estado"], { label: string; color: Color }> = {
  visible: { label: "Visible", color: "success" },
  oculto: { label: "Oculto", color: "warning" },
  eliminado: { label: "Eliminado", color: "default" },
};

export const ESTADO_PUBLICACION: Record<Publicacion["estado"], { label: string; color: Color; hex: string }> = {
  borrador: { label: "Borrador", color: "default", hex: "#6b7280" },
  programada: { label: "Programada", color: "info", hex: "#2563eb" },
  publicando: { label: "Publicando", color: "warning", hex: "#d97706" },
  publicada: { label: "Publicada", color: "success", hex: "#16a34a" },
  fallida: { label: "Fallida", color: "error", hex: "#dc2626" },
  cancelada: { label: "Cancelada", color: "default", hex: "#9ca3af" },
};

export const EDITABLE = ["borrador", "programada", "fallida"];
