"use client";

import { useState } from "react";
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Skeleton, Table, TableBody, TableCell,
  TableHead, TablePagination, TableRow, TextField, Typography,
} from "@mui/material";
import { RotateCcw } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { formatDateTime } from "@/utils/format";
import { notifyError } from "@/utils/notify";
import { Stack } from "./Stack";
import {
  guardarConfigFlujos, reintentarEjecucion, useAccion, useCatalogo, useConfigFlujos, useEjecucion, useEjecuciones, useFlujos,
  type Ejecucion, type FiltrosEjecuciones,
} from "./api";

const color = (e: string) => (e === "error" ? "error" : e === "completado" ? "success" : "default");

function Config() {
  const { data, isLoading } = useConfigFlujos();
  const [form, setForm] = useState<{ max?: string; backoff?: string }>({});
  const guardar = useAccion(guardarConfigFlujos, { ok: "Configuración de reintentos guardada.", error: "No se pudo guardar la configuración.", invalidar: ["config"] });
  if (isLoading || !data) return <Skeleton variant="rounded" height={56} />;
  const max = form.max ?? String(data.max_reintentos);
  const backoff = form.backoff ?? String(data.backoff_segundos);
  return (
    <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} alignItems={{ sm: "center" }} sx={{ mb: 2 }}>
      <TextField size="small" type="number" label="Reintentos automáticos (0 = ninguno)" value={max} onChange={(e) => setForm({ ...form, max: e.target.value })} slotProps={{ htmlInput: { min: 0, max: 10 } }} />
      <TextField size="small" type="number" label="Espera base (segundos)" helperText="Se duplica en cada intento" value={backoff} onChange={(e) => setForm({ ...form, backoff: e.target.value })} slotProps={{ htmlInput: { min: 0, max: 3600 } }} />
      <Box><Button variant="outlined" disabled={guardar.isPending} onClick={() => guardar.mutate({ max_reintentos: Number(max), backoff_segundos: Number(backoff) })}>Guardar</Button></Box>
    </Stack>
  );
}

function Detalle({ id, puede, onClose }: { id: number; puede: boolean; onClose: () => void }) {
  const { data: r, isLoading, error } = useEjecucion(id);
  const reintentar = useAccion(reintentarEjecucion, { ok: "Reintento encolado desde el nodo que falló.", error: "No se pudo reintentar la ejecución.", invalidar: ["ejecuciones", "ejecucion"] });
  const historial = (r?.historial ?? []) as { nodo: string; tipo: string; en: string }[];
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>Ejecución #{id}</DialogTitle>
      <DialogContent>
        {isLoading ? <Skeleton variant="rounded" height={200} /> : error || !r ? <Alert severity="error">No se pudo cargar la ejecución.</Alert> : (
          <Stack spacing={1.5}>
            <Typography variant="body2">
              {r.flujo_nombre} · v{r.version_numero} · {formatDateTime(r.creado_en)} · <Chip size="small" color={color(String(r.estado))} label={String(r.estado)} />
            </Typography>
            {r.error && <Alert severity="error">Falló en el nodo <b>{r.error_nodo || "—"}</b>: {r.error} (reintentos automáticos: {r.reintentos ?? 0})</Alert>}
            <Typography variant="subtitle2">Recorrido</Typography>
            <Box sx={{ overflowX: "auto" }}>
              <Table size="small">
                <TableHead><TableRow><TableCell>Hora</TableCell><TableCell>Nodo</TableCell><TableCell>Tipo</TableCell></TableRow></TableHead>
                <TableBody>
                  {historial.map((h, i) => (
                    <TableRow key={i} selected={!!r.error && h.nodo === r.error_nodo && i === historial.length - 1}>
                      <TableCell>{formatDateTime(h.en)}</TableCell><TableCell>{h.nodo}</TableCell><TableCell>{h.tipo}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Box>
            <Typography variant="subtitle2">Variables</Typography>
            <Typography variant="caption" sx={{ wordBreak: "break-word" }}>{JSON.stringify(Object.fromEntries(Object.entries(r.contexto as Record<string, unknown>).filter(([k]) => !k.startsWith("_")))) }</Typography>
          </Stack>
        )}
      </DialogContent>
      <DialogActions>
        {puede && r?.estado === "error" && (
          <Button startIcon={<RotateCcw size={15} />} disabled={reintentar.isPending} onClick={() => reintentar.mutate(id)}>Reintentar desde el nodo</Button>
        )}
        <Button onClick={onClose}>Cerrar</Button>
      </DialogActions>
    </Dialog>
  );
}

export function EjecucionesView() {
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.flujos.flujo.gestionar);
  const [f, setF] = useState<FiltrosEjecuciones>({ page: 1 });
  const [abierta, setAbierta] = useState<number>();
  const { data, isLoading, error } = useEjecuciones(f);
  const { data: flujos } = useFlujos();
  const { data: catalogo } = useCatalogo();
  const reintentar = useAccion(reintentarEjecucion, { ok: "Reintento encolado desde el nodo que falló.", error: "No se pudo reintentar la ejecución.", invalidar: ["ejecuciones", "ejecucion"] });
  const set = (p: Partial<FiltrosEjecuciones>) => setF({ ...f, ...p, page: 1 });
  if (error) notifyError(error, "No se pudieron cargar las ejecuciones.");

  return (
    <Box>
      {puede && <Config />}
      <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} sx={{ mb: 2 }}>
        <TextField select size="small" label="Flujo" sx={{ minWidth: 180 }} value={f.flow ?? ""} onChange={(e) => set({ flow: e.target.value ? Number(e.target.value) : undefined })}>
          <MenuItem value="">Todos</MenuItem>
          {flujos?.map((x) => <MenuItem key={x.id} value={x.id}>{x.nombre}</MenuItem>)}
        </TextField>
        <TextField select size="small" label="Estado" sx={{ minWidth: 160 }} value={f.estado ?? ""} onChange={(e) => set({ estado: e.target.value || undefined })}>
          <MenuItem value="">Todos</MenuItem>
          {catalogo?.estados_ejecucion.map((x) => <MenuItem key={x.valor} value={x.valor}>{x.etiqueta}</MenuItem>)}
        </TextField>
        <TextField size="small" type="date" label="Desde" value={f.desde ?? ""} onChange={(e) => set({ desde: e.target.value || undefined })} slotProps={{ inputLabel: { shrink: true } }} />
        <TextField size="small" type="date" label="Hasta" value={f.hasta ?? ""} onChange={(e) => set({ hasta: e.target.value || undefined })} slotProps={{ inputLabel: { shrink: true } }} />
      </Stack>
      {isLoading ? <Skeleton variant="rounded" height={240} /> : (
        <Box sx={{ overflowX: "auto" }}>
          <Table size="small">
            <TableHead><TableRow>
              <TableCell>Fecha</TableCell><TableCell>Flujo</TableCell><TableCell>Estado</TableCell><TableCell>Nodo</TableCell><TableCell>Error</TableCell><TableCell align="right">Acciones</TableCell>
            </TableRow></TableHead>
            <TableBody>
              {data?.results.map((r: Ejecucion) => (
                <TableRow key={r.id} hover sx={{ cursor: "pointer" }} onClick={() => setAbierta(r.id)}>
                  <TableCell>{formatDateTime(r.creado_en)}</TableCell>
                  <TableCell>{r.flujo_nombre} v{r.version_numero}</TableCell>
                  <TableCell><Chip size="small" color={color(String(r.estado))} label={catalogo?.estados_ejecucion.find((x) => x.valor === r.estado)?.etiqueta ?? String(r.estado)} /></TableCell>
                  <TableCell>{(r.estado === "error" ? r.error_nodo : r.nodo_actual) || "—"}</TableCell>
                  <TableCell sx={{ maxWidth: 280, wordBreak: "break-word" }}>{r.error || "—"}</TableCell>
                  <TableCell align="right">
                    {puede && r.estado === "error" && (
                      <Button size="small" startIcon={<RotateCcw size={14} />} disabled={reintentar.isPending} onClick={(e) => { e.stopPropagation(); reintentar.mutate(r.id); }}>Reintentar</Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
              {!data?.results.length && <TableRow><TableCell colSpan={6}>No hay ejecuciones con esos filtros.</TableCell></TableRow>}
            </TableBody>
          </Table>
          <TablePagination component="div" count={data?.count ?? 0} page={f.page - 1} rowsPerPage={20} rowsPerPageOptions={[20]} onPageChange={(_, p) => setF({ ...f, page: p + 1 })} labelDisplayedRows={({ from, to, count }) => `${from}–${to} de ${count}`} />
        </Box>
      )}
      {abierta && <Detalle id={abierta} puede={puede} onClose={() => setAbierta(undefined)} />}
    </Box>
  );
}
