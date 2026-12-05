import type { CaseNoteTipo, CasePrioridad } from "./types";

export const PRIORIDAD_META: Record<
  CasePrioridad,
  { label: string; color: "default" | "info" | "warning" | "error" }
> = {
  baja: { label: "Baja", color: "default" },
  media: { label: "Media", color: "info" },
  alta: { label: "Alta", color: "warning" },
  urgente: { label: "Urgente", color: "error" },
};

export const SEMAFORO_META: Record<
  string,
  {
    label: string;
    chipColor: "error" | "warning" | "success" | "default";
    hex: string;
  }
> = {
  vencida: { label: "Vencida", chipColor: "error", hex: "#ef4444" },
  hoy: { label: "Para hoy", chipColor: "warning", hex: "#f59e0b" },
  futura: { label: "Programada", chipColor: "success", hex: "#10b981" },
  sin_actividades: { label: "Sin actividad", chipColor: "default", hex: "#64748b" },
  completada: { label: "Completada", chipColor: "success", hex: "#10b981" },
  cancelada: { label: "Cancelada", chipColor: "default", hex: "#94a3b8" },
};

export const NOTE_TIPO_LABELS: Record<CaseNoteTipo, string> = {
  nota: "Nota interna",
  llamada: "Registro de llamada",
  mensaje: "Mensaje",
  sistema: "Evento del sistema",
};
