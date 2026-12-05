"use client";

import { useState } from "react";
import { Alert, Box, Button, Card, CardContent, Chip, MenuItem, Skeleton, Stack, TextField, Typography } from "@mui/material";
import { Sparkles } from "lucide-react";
import { useCanales } from "@/features/campanas/api";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDate } from "@/utils/format";
import { PERMISOS } from "@/utils/permisos";
import { type TemaIA, useGenerarReporteIA, useReportesIA } from "./reportesApi";

/** Banner de alerta de sentimiento negativo (último reporte de cada canal). */
export function AlertaSentimiento() {
  const { data } = useReportesIA("", true);
  const ultimos = [...new Map((data ?? []).map((r) => [r.canal, r])).values()];
  if (!ultimos.length) return null;
  return (
    <Stack spacing={1} sx={{ mb: 2 }}>
      {ultimos.map((r) => (
        <Alert key={r.id} severity="warning">
          Sentimiento negativo en <b>{r.canal_nombre}</b>: {r.porcentaje_negativo}% de los mensajes
          ({r.mensajes_negativos} de {r.total_mensajes}) del {formatDate(r.desde)} al {formatDate(r.hasta)}.
        </Alert>
      ))}
    </Stack>
  );
}

export function ReportesIATab() {
  const [canal, setCanal] = useState<number | "">("");
  const canales = useCanales();
  const { data, isLoading } = useReportesIA(canal);
  const generar = useGenerarReporteIA();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.ia.reporte.generar);

  return (
    <Box>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Cada lunes se genera un reporte por canal con la semana anterior: resumen, temas frecuentes y alerta de sentimiento negativo.
      </Typography>
      <Stack direction="row" spacing={1.5} sx={{ mb: 2, flexWrap: "wrap", alignItems: "center" }}>
        <TextField select size="small" label="Canal" value={canal} onChange={(e) => setCanal(e.target.value === "" ? "" : Number(e.target.value))} sx={{ minWidth: 220 }}>
          <MenuItem value="">Todos</MenuItem>
          {canales.data?.map((c) => <MenuItem key={c.id} value={c.id}>{c.nombre}</MenuItem>)}
        </TextField>
        {puede && (
          <Button variant="contained" startIcon={<Sparkles size={16} />} disabled={canal === "" || generar.isPending} onClick={() => canal !== "" && generar.mutate(canal)}>
            {generar.isPending ? "Generando…" : "Generar semana anterior"}
          </Button>
        )}
      </Stack>
      {isLoading ? <Skeleton variant="rounded" height={180} /> : (
        <Stack spacing={2}>
          {!data?.length && <Typography color="text.secondary">Aún no hay reportes de IA.</Typography>}
          {data?.map((r) => (
            <Card key={r.id} variant="outlined"><CardContent>
              <Stack direction="row" spacing={1} sx={{ alignItems: "center", flexWrap: "wrap", mb: 1 }}>
                <Typography sx={{ fontWeight: 700 }}>{r.canal_nombre} · {formatDate(r.desde)} – {formatDate(r.hasta)}</Typography>
                {r.alerta_sentimiento && <Chip size="small" color="warning" label="Alerta de sentimiento" />}
                {r.es_mock && <Chip size="small" variant="outlined" label="Modo mock" />}
              </Stack>
              {r.estado === "sin_datos" ? <Typography color="text.secondary">Sin mensajes en el periodo.</Typography> : (
                <>
                  <Typography variant="body2" sx={{ mb: 1 }}>
                    {r.resumen || (r.error ? `Sin resumen de IA: ${r.error}` : "Sin resumen.")}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    {r.total_mensajes} mensajes · {r.porcentaje_negativo}% negativos · USD {r.costo_usd}
                  </Typography>
                  <Stack component="ul" sx={{ pl: 2.5, m: 0, mt: 1 }}>
                    {(r.temas as unknown as TemaIA[]).map((t) => (
                      <li key={t.tema}><Typography variant="body2"><b>{t.tema}</b> ({t.mensajes} mensajes)</Typography></li>
                    ))}
                  </Stack>
                </>
              )}
            </CardContent></Card>
          ))}
        </Stack>
      )}
    </Box>
  );
}
