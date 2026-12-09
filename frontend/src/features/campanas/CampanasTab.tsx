"use client";

import { useState } from "react";
import { Box, Button, Chip, IconButton, LinearProgress, Skeleton, Table, TableBody, TableCell, TableHead, TableRow, Tooltip, Typography } from "@mui/material";
import { BarChart3, CalendarClock, Pause, Play, Plus, X } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDateTime } from "@/utils/format";
import { PERMISOS } from "@/utils/permisos";
import { type AccionCampana, type Campana, useAccionCampana, useCampanas, useCanales } from "./api";
import { CampanaDialog } from "./CampanaDialog";
import { MetricasCampanaDialog } from "./MetricasCampanaDialog";
import { ESTADO_CAMPANA, resumenDe } from "./estado";

export function CampanasTab() {
  const { data, isLoading } = useCampanas();
  const canales = useCanales();
  const accion = useAccionCampana();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.campanas.campana.gestionar);
  const [abierto, setAbierto] = useState(false);
  const [metricas, setMetricas] = useState<Campana | null>(null);
  const canal = (id: number) => canales.data?.find((c) => c.id === id)?.nombre ?? `#${id}`;

  const btn = (c: Campana, a: AccionCampana, titulo: string, icono: React.ReactNode, estados: Campana["estado"][]) =>
    estados.includes(c.estado) && (
      <Tooltip title={titulo}><span><IconButton size="small" aria-label={titulo} disabled={accion.isPending} onClick={() => accion.mutate({ id: c.id, accion: a })}>{icono}</IconButton></span></Tooltip>
    );

  return (
    <Box>
      {puede && <Button variant="contained" startIcon={<Plus size={16} />} sx={{ mb: 2 }} onClick={() => setAbierto(true)}>Nueva campaña</Button>}
      {isLoading ? <Skeleton variant="rounded" height={200} /> : !data?.length ? (
        <Typography color="text.secondary">Aún no hay campañas.</Typography>
      ) : (
        <Table size="small">
          <TableHead><TableRow><TableCell>Nombre</TableCell><TableCell>Canal</TableCell><TableCell>Estado</TableCell><TableCell sx={{ minWidth: 180 }}>Progreso</TableCell><TableCell>Programada</TableCell><TableCell align="right">Acciones</TableCell></TableRow></TableHead>
          <TableBody>
            {data.map((c) => {
              const r = resumenDe(c);
              const hechos = r.enviados + r.fallidos + r.omitidos;
              const e = ESTADO_CAMPANA[c.estado];
              return (
                <TableRow key={c.id}>
                  <TableCell>{c.nombre}</TableCell>
                  <TableCell>{canal(c.canal)}</TableCell>
                  <TableCell><Chip size="small" label={e.label} color={e.color} /></TableCell>
                  <TableCell>
                    <LinearProgress variant="determinate" value={r.total ? (100 * hechos) / r.total : 0} sx={{ mb: 0.5 }} />
                    <Typography variant="caption" color="text.secondary">{r.enviados} enviados · {r.fallidos} fallidos · {r.omitidos} omitidos · {r.pendientes} pendientes</Typography>
                  </TableCell>
                  <TableCell>{formatDateTime(c.programada_en)}</TableCell>
                  <TableCell align="right">
                    <Tooltip title="Métricas"><IconButton size="small" aria-label="Métricas" onClick={() => setMetricas(c)}><BarChart3 size={16} /></IconButton></Tooltip>
                    {puede && <>
                      {btn(c, "programar", "Programar", <CalendarClock size={16} />, ["borrador"])}
                      {btn(c, "lanzar", c.estado === "pausada" ? "Reanudar" : "Lanzar ahora", <Play size={16} />, ["borrador", "programada", "pausada"])}
                      {btn(c, "pausar", "Pausar", <Pause size={16} />, ["en_curso"])}
                      {btn(c, "cancelar", "Cancelar", <X size={16} />, ["borrador", "programada", "en_curso", "pausada"])}
                    </>}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
      <CampanaDialog open={abierto} onClose={() => setAbierto(false)} />
      <MetricasCampanaDialog campana={metricas} onClose={() => setMetricas(null)} />
    </Box>
  );
}
