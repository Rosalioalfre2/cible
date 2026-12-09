"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert, Box, Chip, Skeleton, Typography } from "@mui/material";
import { parseApiError } from "@/utils/apiError";
import { formatDateTime } from "@/utils/format";
import { getContactTimeline } from "../api";

const DIRECCION: Record<string, string> = { entrante: "Contacto", saliente: "Equipo", interna: "Nota interna" };

/** Mensajes y notas de todas las conversaciones del contacto, de todos los canales. */
export function ContactTimelineTab({ contactId }: { contactId: number }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["contacts", "timeline", contactId],
    queryFn: () => getContactTimeline(contactId),
  });
  if (isLoading) return <Skeleton variant="rounded" height={160} />;
  if (error) return <Alert severity="error">{parseApiError(error, "No se pudo cargar la línea de tiempo.").message}</Alert>;
  if (!data?.length) return <Typography variant="body2" color="text.secondary">Sin conversaciones registradas.</Typography>;
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
      {data.map((e, i) => (
        <Box key={`${e.conversacion_id}-${e.fecha}-${i}`} sx={{ borderLeft: 3, borderColor: "divider", pl: 1.5 }}>
          <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
            <Chip size="small" variant="outlined" label={e.canal} />
            <Typography variant="caption" color="text.secondary">
              {formatDateTime(e.fecha)} · {e.es_bot ? "Bot" : (e.autor ?? DIRECCION[e.direccion] ?? e.direccion)}
            </Typography>
          </Box>
          <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{e.contenido}</Typography>
        </Box>
      ))}
    </Box>
  );
}

interface Resumen { id: number; texto: string; es_mock: boolean; creado_en: string }

/** Resúmenes de IA guardados (se generan desde la bandeja). */
export function ContactSummariesTab({ resumenes }: { resumenes: Record<string, unknown>[] }) {
  const lista = resumenes as unknown as Resumen[];
  if (!lista.length) return <Typography variant="body2" color="text.secondary">Aún no hay resúmenes. Genera uno desde la conversación en la bandeja.</Typography>;
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
      {lista.map((r) => (
        <Box key={r.id}>
          <Typography variant="caption" color="text.secondary">{formatDateTime(r.creado_en)}{r.es_mock ? " · simulado (sin API key)" : ""}</Typography>
          <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{r.texto}</Typography>
        </Box>
      ))}
    </Box>
  );
}
