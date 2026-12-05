import type { Campana, ResumenCampana } from "./api";

export const ESTADO_CAMPANA: Record<Campana["estado"], { label: string; color: "default" | "info" | "warning" | "success" | "error" }> = {
  borrador: { label: "Borrador", color: "default" },
  programada: { label: "Programada", color: "info" },
  en_curso: { label: "En curso", color: "warning" },
  pausada: { label: "Pausada", color: "default" },
  completada: { label: "Completada", color: "success" },
  cancelada: { label: "Cancelada", color: "error" },
};

export const resumenDe = (c: Campana) => c.resumen as unknown as ResumenCampana;

export function fmtSeg(s: number | null | undefined): string {
  if (s == null) return "—";
  if (s < 60) return `${Math.round(s)} s`;
  if (s < 3600) return `${(s / 60).toFixed(1)} min`;
  return `${(s / 3600).toFixed(1)} h`;
}
