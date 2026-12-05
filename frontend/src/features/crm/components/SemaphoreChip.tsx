"use client";

import { Chip, Tooltip } from "@mui/material";
import { AlertCircle, CalendarCheck, CalendarClock, CircleDashed } from "lucide-react";
import { formatDate } from "@/utils/format";
import { SEMAFORO_META } from "../constants";
import type { ProximaActividadSnapshot } from "../types";

interface SemaphoreChipProps {
  semaforo?: string;
  proximaActividad?: ProximaActividadSnapshot | Record<string, unknown> | null;
  size?: "small" | "medium";
}

export function SemaphoreChip({
  semaforo = "sin_actividades",
  proximaActividad,
  size = "small",
}: SemaphoreChipProps) {
  const meta = SEMAFORO_META[semaforo] ?? SEMAFORO_META.sin_actividades;
  const act = proximaActividad as ProximaActividadSnapshot | null | undefined;

  const Icon =
    semaforo === "vencida"
      ? AlertCircle
      : semaforo === "hoy"
        ? CalendarClock
        : semaforo === "futura"
          ? CalendarCheck
          : CircleDashed;

  const tooltip = act?.resumen
    ? `${act.tipo_nombre || "Actividad"}: ${act.resumen} (${formatDate(act.fecha_vencimiento)}${act.hora_vencimiento ? ` ${act.hora_vencimiento}` : ""})`
    : meta.label;

  return (
    <Tooltip title={tooltip}>
      <Chip
        size={size}
        color={meta.chipColor}
        variant={semaforo === "sin_actividades" ? "outlined" : "filled"}
        icon={<Icon size={13} />}
        label={
          act?.fecha_vencimiento
            ? `${meta.label} · ${formatDate(act.fecha_vencimiento)}`
            : meta.label
        }
        sx={{ fontWeight: 600, fontSize: 11 }}
      />
    </Tooltip>
  );
}
