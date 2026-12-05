"use client";

import { useMemo, useState } from "react";
import dayjs from "dayjs";
import { useQuery } from "@tanstack/react-query";
import FullCalendar from "@fullcalendar/react";
import type { DatesSetInfo, EventClickInfo, EventInput } from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/react/daygrid";
import timeGridPlugin from "@fullcalendar/react/timegrid";
import listPlugin from "@fullcalendar/react/list";
import interactionPlugin from "@fullcalendar/react/interaction";
import classicThemePlugin from "@fullcalendar/react/themes/classic";
import esLocale from "@fullcalendar/react/locales/es";
import "@fullcalendar/react/skeleton.css";
import "@fullcalendar/react/themes/classic/theme.css";
import "@fullcalendar/react/themes/classic/palette.css";
import { Alert, Box, Card, Chip, Skeleton, Typography } from "@mui/material";
import { useAuthStore } from "@/store/useAuthStore";
import { listCalendarEvents } from "../api";
import { SEMAFORO_META } from "../constants";
import type { CaseFilters } from "../types";

interface CalendarViewProps {
  filters: CaseFilters;
  onSelectCase: (caseId: number) => void;
}

export function CalendarView({ filters, onSelectCase }: CalendarViewProps) {
  const themeMode = useAuthStore((s) => s.themeMode);
  const [range, setRange] = useState<{ desde: string; hasta: string }>(() => ({
    desde: dayjs().startOf("month").subtract(7, "day").format("YYYY-MM-DD"),
    hasta: dayjs().endOf("month").add(7, "day").format("YYYY-MM-DD"),
  }));

  const calendarQuery = useQuery({
    queryKey: [
      "crm",
      "calendar",
      range.desde,
      range.hasta,
      filters.tablero,
      filters.departamento,
      filters.asignado_a,
    ],
    queryFn: () =>
      listCalendarEvents({
        desde: range.desde,
        hasta: range.hasta,
        tablero: filters.tablero,
        departamento: filters.departamento,
        asignado_a:
          filters.asignado_a && filters.asignado_a !== "sin_asignar"
            ? filters.asignado_a
            : undefined,
      }),
  });

  const events: EventInput[] = useMemo(
    () =>
      (calendarQuery.data ?? []).map((ev) => {
        const semColor = SEMAFORO_META[ev.semaforo]?.hex || ev.color || "#0d9488";
        return {
          id: ev.id,
          title: `${ev.caso_codigo} · ${ev.titulo}`,
          start: ev.hora ? `${ev.fecha}T${ev.hora}:00` : ev.fecha,
          allDay: !ev.hora,
          backgroundColor: semColor,
          borderColor: semColor,
          textColor: "#ffffff",
          extendedProps: {
            casoId: ev.caso_id,
            tipoEvento: ev.tipo_evento,
            semaforo: ev.semaforo,
            etapa: ev.etapa_nombre,
            asignado: ev.asignado_a_nombre,
          },
        };
      }),
    [calendarQuery.data],
  );

  const handleDatesSet = (info: DatesSetInfo) => {
    const nextDesde = dayjs(info.start).format("YYYY-MM-DD");
    const nextHasta = dayjs(info.end).format("YYYY-MM-DD");
    if (nextDesde !== range.desde || nextHasta !== range.hasta) {
      setRange({ desde: nextDesde, hasta: nextHasta });
    }
  };

  const handleEventClick = (info: EventClickInfo) => {
    const casoId = Number(info.event.extendedProps?.casoId);
    if (Number.isFinite(casoId) && casoId > 0) {
      onSelectCase(casoId);
    }
  };

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
        <Typography variant="caption" color="text.secondary">
          Leyenda semáforo:
        </Typography>
        <Chip size="small" color="error" label="Vencida" />
        <Chip size="small" color="warning" label="Hoy" />
        <Chip size="small" color="success" label="Programada / Completada" />
      </Box>

      {calendarQuery.isError && (
        <Alert severity="error">
          Error al cargar eventos del calendario:{" "}
          {calendarQuery.error instanceof Error
            ? calendarQuery.error.message
            : "Error inesperado"}
        </Alert>
      )}

      <Card variant="outlined" sx={{ p: 2 }}>
        {calendarQuery.isLoading && !calendarQuery.data ? (
          <Skeleton variant="rounded" height={520} />
        ) : (
          <Box data-color-scheme={themeMode} sx={{ "& .fc": { fontSize: 13 } }}>
            <FullCalendar
              plugins={[
                dayGridPlugin,
                timeGridPlugin,
                listPlugin,
                interactionPlugin,
                classicThemePlugin,
              ]}
              locales={[esLocale]}
              locale="es"
              initialView="dayGridMonth"
              headerToolbar={{
                left: "prev,next today",
                center: "title",
                right: "dayGridMonth,timeGridWeek,listWeek",
              }}
              height="auto"
              events={events}
              datesSet={handleDatesSet}
              eventClick={handleEventClick}
              dayMaxEvents={4}
            />
          </Box>
        )}
      </Card>
    </Box>
  );
}
