"use client";

import { useMemo, useState } from "react";
import dayjs from "dayjs";
import FullCalendar from "@fullcalendar/react";
import type { DateClickInfo, DatesSetInfo, EventClickInfo, EventInput } from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/react/daygrid";
import timeGridPlugin from "@fullcalendar/react/timegrid";
import listPlugin from "@fullcalendar/react/list";
import interactionPlugin from "@fullcalendar/react/interaction";
import classicThemePlugin from "@fullcalendar/react/themes/classic";
import esLocale from "@fullcalendar/react/locales/es";
import "@fullcalendar/react/skeleton.css";
import "@fullcalendar/react/themes/classic/theme.css";
import "@fullcalendar/react/themes/classic/palette.css";
import { Box, Button, Card, Chip, Skeleton, Stack } from "@mui/material";
import { Plus } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { type Publicacion, usePublicaciones } from "./api";
import { ESTADO_PUBLICACION } from "./estado";
import { PublicacionDialog } from "./PublicacionDialog";

export function CalendarioTab() {
  const themeMode = useAuthStore((s) => s.themeMode);
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.social.publicacion.gestionar);
  const [rango, setRango] = useState(() => ({
    desde: dayjs().startOf("month").subtract(7, "day").toISOString(),
    hasta: dayjs().endOf("month").add(7, "day").toISOString(),
  }));
  const { data, isLoading } = usePublicaciones(rango.desde, rango.hasta);
  const [dialogo, setDialogo] = useState<{ pub: Publicacion | null; fecha: Date | null } | null>(null);

  const eventos: EventInput[] = useMemo(
    () => (data ?? []).filter((p) => p.programada_en).map((p) => {
      const color = ESTADO_PUBLICACION[p.estado ?? "borrador"].hex;
      return {
        id: String(p.id), start: p.programada_en!, backgroundColor: color, borderColor: color, textColor: "#fff",
        title: `${p.canal_nombre}: ${(p.texto || "(solo adjunto)").slice(0, 40)}`,
      };
    }),
    [data],
  );

  const alCambiarRango = (info: DatesSetInfo) => {
    const desde = info.start.toISOString(), hasta = info.end.toISOString();
    if (desde !== rango.desde || hasta !== rango.hasta) setRango({ desde, hasta });
  };

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
      <Stack direction="row" spacing={1} sx={{ alignItems: "center", flexWrap: "wrap", gap: 1 }}>
        {puede && <Button variant="contained" startIcon={<Plus size={16} />} onClick={() => setDialogo({ pub: null, fecha: null })}>Nueva publicación</Button>}
        {Object.values(ESTADO_PUBLICACION).map((e) => <Chip key={e.label} size="small" label={e.label} sx={{ bgcolor: e.hex, color: "#fff" }} />)}
      </Stack>
      <Card variant="outlined" sx={{ p: 2 }}>
        {isLoading && !data ? <Skeleton variant="rounded" height={520} /> : (
          <Box data-color-scheme={themeMode} sx={{ "& .fc": { fontSize: 13 } }}>
            <FullCalendar
              plugins={[dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin, classicThemePlugin]}
              locales={[esLocale]} locale="es" initialView="dayGridMonth"
              headerToolbar={{ left: "prev,next today", center: "title", right: "dayGridMonth,timeGridWeek,listWeek" }}
              height="auto" events={eventos} datesSet={alCambiarRango} dayMaxEvents={4}
              eventTimeFormat={{ hour: "2-digit", minute: "2-digit", hour12: false }}
              dateClick={(i: DateClickInfo) => puede && setDialogo({ pub: null, fecha: dayjs(i.date).hour(9).toDate() })}
              eventClick={(i: EventClickInfo) => setDialogo({ pub: data?.find((p) => String(p.id) === i.event.id) ?? null, fecha: null })}
            />
          </Box>
        )}
      </Card>
      <PublicacionDialog abierto={!!dialogo} publicacion={dialogo?.pub ?? null} fechaInicial={dialogo?.fecha ?? null} puedeGestionar={puede} onClose={() => setDialogo(null)} />
    </Box>
  );
}
