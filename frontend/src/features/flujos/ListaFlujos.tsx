"use client";

import { useState } from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, Skeleton, Tab, Table, TableBody, TableCell,
  TableHead, TableRow, Tabs, TextField, Tooltip, Typography,
} from "@mui/material";
import { Plus, Power, Settings, Trash2, Workflow } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { formatDateTime } from "@/utils/format";
import { parseApiError } from "@/utils/apiError";
import { Stack } from "./Stack";
import { unwrap, useAccion, useEjecuciones, useFlujos, type Flujo } from "./api";

const esquema = z.object({
  nombre: z.string().trim().min(1, "El nombre es obligatorio.").max(120, "Máximo 120 caracteres."),
  descripcion: z.string().trim(),
});
type Form = z.infer<typeof esquema>;

function NuevoDialog({ flujo, onClose }: { flujo: Flujo | null; onClose: () => void }) {
  const { register, handleSubmit, setError, formState: { errors } } = useForm<Form>({
    resolver: zodResolver(esquema), defaultValues: { nombre: flujo?.nombre ?? "", descripcion: flujo?.descripcion ?? "" },
  });
  const guardar = useAccion((body: Form) => flujo
    ? unwrap(apiClient.PATCH("/api/flujos/flujos/{id}/", { params: { path: { id: flujo.id } }, body }))
    : unwrap(apiClient.POST("/api/flujos/flujos/", { body })),
  { ok: flujo ? "Flujo actualizado." : "Flujo creado con una versión inicial vacía.", error: "No se pudo guardar el flujo.", invalidar: ["lista", "flujo"] });
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="xs">
      <form onSubmit={handleSubmit((v) => guardar.mutate(v, {
        onSuccess: onClose,
        onError: (e) => Object.entries(parseApiError(e).fieldErrors).forEach(([k, m]) => k in v && setError(k as keyof Form, { message: m[0] })),
      }))}>
        <DialogTitle>{flujo ? "Editar flujo" : "Nuevo flujo"}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <TextField autoFocus label="Nombre" {...register("nombre")} error={!!errors.nombre} helperText={errors.nombre?.message} />
            <TextField label="Descripción" multiline minRows={2} {...register("descripcion")} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancelar</Button>
          <Button type="submit" variant="contained" disabled={guardar.isPending}>Guardar</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

function Ejecuciones() {
  const { data, isLoading } = useEjecuciones();
  if (isLoading) return <Skeleton variant="rounded" height={200} />;
  return (
    <Box sx={{ overflowX: "auto" }}>
      <Table size="small">
        <TableHead><TableRow><TableCell>Fecha</TableCell><TableCell>Flujo</TableCell><TableCell>Versión</TableCell><TableCell>Estado</TableCell><TableCell>Nodo actual</TableCell><TableCell>Conversación</TableCell></TableRow></TableHead>
        <TableBody>
          {data?.map((r) => (
            <TableRow key={r.id}>
              <TableCell>{formatDateTime(r.creado_en)}</TableCell><TableCell>{r.flujo_nombre}</TableCell><TableCell>v{r.version_numero}</TableCell>
              <TableCell><Chip size="small" color={r.estado === "error" ? "error" : r.estado === "completado" ? "success" : "default"} label={String(r.estado)} />{r.error ? ` ${r.error}` : ""}</TableCell>
              <TableCell>{r.nodo_actual || "—"}</TableCell><TableCell>{r.conversacion_id ?? "—"}</TableCell>
            </TableRow>
          ))}
          {!data?.length && <TableRow><TableCell colSpan={6}>Aún no hay ejecuciones.</TableCell></TableRow>}
        </TableBody>
      </Table>
    </Box>
  );
}

export function ListaFlujos() {
  const [tab, setTab] = useState(0);
  const { data, isLoading } = useFlujos();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.flujos.flujo.gestionar);
  const [dlg, setDlg] = useState<Flujo | "nuevo" | null>(null);
  const eliminar = useAccion((id: number) => unwrap(apiClient.DELETE("/api/flujos/flujos/{id}/", { params: { path: { id } } })),
    { ok: "Flujo eliminado.", error: "No se pudo eliminar el flujo.", invalidar: ["lista"] });
  const desactivar = useAccion((id: number) => unwrap(apiClient.POST("/api/flujos/flujos/{id}/desactivar/", { params: { path: { id } } })),
    { ok: "Flujo desactivado.", error: "No se pudo desactivar el flujo.", invalidar: ["lista"] });

  return (
    <Box sx={{ maxWidth: 1000, mx: "auto" }}>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
        <Box>
          <Typography variant="h5" sx={{ fontWeight: 800 }}>Flujos de comunicación</Typography>
          <Typography variant="body2" color="text.secondary">Constructor visual con versionado, validación y simulador.</Typography>
        </Box>
        {puede && <Button variant="contained" startIcon={<Plus size={16} />} onClick={() => setDlg("nuevo")}>Nuevo flujo</Button>}
      </Stack>
      <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 2, borderBottom: 1, borderColor: "divider" }}>
        <Tab label="Flujos" /><Tab label="Ejecuciones recientes" />
      </Tabs>
      {tab === 1 ? <Ejecuciones /> : isLoading ? <Skeleton variant="rounded" height={200} /> : (
        <Stack spacing={1.5}>
          {!data?.length && <Typography color="text.secondary">Aún no hay flujos. Crea el primero.</Typography>}
          {data?.map((f) => (
            <Stack key={f.id} direction={{ xs: "column", sm: "row" }} spacing={1.5} alignItems={{ sm: "center" }} sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Typography component={Link} href={`/flujos/${f.id}`} sx={{ fontWeight: 700, color: "inherit", textDecoration: "none", "&:hover": { textDecoration: "underline" } }}>{f.nombre}</Typography>
                <Typography variant="body2" color="text.secondary" noWrap>{f.descripcion || "Sin descripción"}</Typography>
                <Typography variant="caption" color="text.secondary">
                  {f.version_activa_numero ? `Versión activa v${f.version_activa_numero}` : "Sin versión publicada"} · Actualizado {formatDateTime(f.actualizado_en)}
                </Typography>
              </Box>
              <Chip size="small" color={f.activo ? "success" : "default"} label={f.activo ? "Activo" : "Inactivo"} />
              <Stack direction="row">
                <Tooltip title="Abrir editor"><IconButton component={Link} href={`/flujos/${f.id}`}><Workflow size={17} /></IconButton></Tooltip>
                {puede && (
                  <>
                    <Tooltip title="Nombre y descripción"><IconButton onClick={() => setDlg(f)}><Settings size={17} /></IconButton></Tooltip>
                    {f.activo && <Tooltip title="Desactivar"><IconButton onClick={() => confirm(`¿Desactivar «${f.nombre}»?`) && desactivar.mutate(f.id)}><Power size={17} /></IconButton></Tooltip>}
                    <Tooltip title="Eliminar"><IconButton color="error" onClick={() => confirm(`¿Eliminar «${f.nombre}» y todas sus versiones?`) && eliminar.mutate(f.id)}><Trash2 size={17} /></IconButton></Tooltip>
                  </>
                )}
              </Stack>
            </Stack>
          ))}
        </Stack>
      )}
      {dlg && <NuevoDialog key={dlg === "nuevo" ? "n" : dlg.id} flujo={dlg === "nuevo" ? null : dlg} onClose={() => setDlg(null)} />}
    </Box>
  );
}
