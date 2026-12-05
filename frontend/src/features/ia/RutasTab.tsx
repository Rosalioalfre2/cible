"use client";

import { useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, IconButton, MenuItem, Skeleton, Switch, TextField, Tooltip, Typography } from "@mui/material";
import { Stack } from "./Stack";
import { Pencil, Trash2 } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { parseApiError } from "@/utils/apiError";
import { modelosDe, unwrap, useAccion, useFunciones, useProveedores, useRutas, type Proveedor, type Ruta } from "./api";

const esquema = z.object({
  proveedor: z.string().min(1, "Elige un proveedor."),
  modelo: z.string().min(1, "Elige un modelo."),
  fallback_proveedor: z.string(),
  fallback_modelo: z.string(),
  temperatura: z.string().refine((v) => v !== "" && +v >= 0 && +v <= 2, "Entre 0 y 2."),
  max_tokens: z.string().refine((v) => Number.isInteger(+v) && +v >= 1, "Entero mayor a 0."),
  activo: z.boolean(),
}).refine((v) => !v.fallback_proveedor || v.fallback_modelo, { path: ["fallback_modelo"], message: "Indica el modelo de respaldo." });
type Form = z.infer<typeof esquema>;

function RutaDialog({ funcion, nombre, ruta, proveedores, onClose }: {
  funcion: string; nombre: string; ruta?: Ruta; proveedores: Proveedor[]; onClose: () => void;
}) {
  const { register, control, handleSubmit, setError, setValue, formState: { errors } } = useForm<Form>({
    resolver: zodResolver(esquema),
    defaultValues: {
      proveedor: ruta ? String(ruta.proveedor) : "", modelo: ruta?.modelo ?? "",
      fallback_proveedor: ruta?.fallback_proveedor ? String(ruta.fallback_proveedor) : "",
      fallback_modelo: ruta?.fallback_modelo ?? "", temperatura: String(ruta?.temperatura ?? 0.3),
      max_tokens: String(ruta?.max_tokens ?? 1024), activo: ruta?.activo ?? true,
    },
  });
  const prov = useWatch({ control, name: "proveedor" });
  const fprov = useWatch({ control, name: "fallback_proveedor" });
  const de = (id: string) => modelosDe(proveedores.find((p) => String(p.id) === id));

  const guardar = useAccion(async (v: Form) => {
    const body = {
      funcion: funcion as never, proveedor: +v.proveedor, modelo: v.modelo,
      fallback_proveedor: v.fallback_proveedor ? +v.fallback_proveedor : null,
      fallback_modelo: v.fallback_proveedor ? v.fallback_modelo : "",
      temperatura: +v.temperatura, max_tokens: +v.max_tokens, activo: v.activo,
    };
    return ruta
      ? unwrap(apiClient.PATCH("/api/ia/rutas/{id}/", { params: { path: { id: ruta.id } }, body }))
      : unwrap(apiClient.POST("/api/ia/rutas/", { body }));
  }, { ok: "Ruta guardada.", error: "No se pudo guardar la ruta.", invalidar: ["rutas"] });

  const enviar = handleSubmit((v) => guardar.mutate(v, {
    onSuccess: onClose,
    onError: (e) => Object.entries(parseApiError(e).fieldErrors).forEach(([k, m]) => k in v && setError(k as keyof Form, { message: m[0] })),
  }));

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <form onSubmit={enviar}>
        <DialogTitle>Ruta: {nombre}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Stack direction="row" spacing={1}>
              <Controller control={control} name="proveedor" render={({ field }) => (
                <TextField select fullWidth label="Proveedor" {...field} onChange={(e) => { field.onChange(e); setValue("modelo", ""); }} error={!!errors.proveedor} helperText={errors.proveedor?.message}>
                  {proveedores.map((p) => <MenuItem key={p.id} value={String(p.id)}>{p.nombre}</MenuItem>)}
                </TextField>
              )} />
              <Controller control={control} name="modelo" render={({ field }) => (
                <TextField select fullWidth label="Modelo" {...field} error={!!errors.modelo} helperText={errors.modelo?.message}>
                  {de(prov).map((m) => <MenuItem key={m} value={m}>{m}</MenuItem>)}
                </TextField>
              )} />
            </Stack>
            <Stack direction="row" spacing={1}>
              <Controller control={control} name="fallback_proveedor" render={({ field }) => (
                <TextField select fullWidth label="Respaldo (opcional)" {...field} onChange={(e) => { field.onChange(e); setValue("fallback_modelo", ""); }}>
                  <MenuItem value="">Sin respaldo</MenuItem>
                  {proveedores.map((p) => <MenuItem key={p.id} value={String(p.id)}>{p.nombre}</MenuItem>)}
                </TextField>
              )} />
              <Controller control={control} name="fallback_modelo" render={({ field }) => (
                <TextField select fullWidth label="Modelo de respaldo" disabled={!fprov} {...field} error={!!errors.fallback_modelo} helperText={errors.fallback_modelo?.message}>
                  {de(fprov).map((m) => <MenuItem key={m} value={m}>{m}</MenuItem>)}
                </TextField>
              )} />
            </Stack>
            <Stack direction="row" spacing={1}>
              <TextField fullWidth type="number" label="Temperatura" slotProps={{ htmlInput: { step: 0.1, min: 0, max: 2 } }} {...register("temperatura")} error={!!errors.temperatura} helperText={errors.temperatura?.message} />
              <TextField fullWidth type="number" label="Máx. tokens" {...register("max_tokens")} error={!!errors.max_tokens} helperText={errors.max_tokens?.message} />
            </Stack>
            <Controller control={control} name="activo" render={({ field }) => (
              <FormControlLabel control={<Switch checked={field.value} onChange={field.onChange} />} label="Ruta activa" />
            )} />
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

export function RutasTab() {
  const { data: cat, isLoading: l1 } = useFunciones();
  const { data: rutas, isLoading: l2 } = useRutas();
  const { data: provs, isLoading: l3 } = useProveedores();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.ia.proveedor.gestionar);
  const [editando, setEditando] = useState<string | null>(null);
  const eliminar = useAccion((id: number) => unwrap(apiClient.DELETE("/api/ia/rutas/{id}/", { params: { path: { id } } })),
    { ok: "Ruta eliminada.", error: "No se pudo eliminar la ruta.", invalidar: ["rutas"] });

  if (l1 || l2 || l3) return <Skeleton variant="rounded" height={260} />;
  const nombreProv = (id?: number | null) => provs?.find((p) => p.id === id)?.nombre ?? "—";
  const fun = cat?.funciones.find((f) => f.clave === editando);
  return (
    <Box>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Cada función del CRM usa un proveedor y modelo; si falla se intenta el respaldo.
      </Typography>
      <Stack spacing={1.5}>
        {cat?.funciones.map((f) => {
          const r = rutas?.find((x) => x.funcion === f.clave);
          return (
            <Stack key={f.clave} direction={{ xs: "column", sm: "row" }} spacing={1.5} alignItems={{ sm: "center" }}
              sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
              <Box sx={{ flex: 1 }}>
                <Typography sx={{ fontWeight: 700 }}>{f.nombre}</Typography>
                <Typography variant="body2" color="text.secondary">
                  {r ? `${nombreProv(r.proveedor)} · ${r.modelo}${r.fallback_proveedor ? ` → respaldo ${nombreProv(r.fallback_proveedor)} · ${r.fallback_modelo}` : ""} · T=${r.temperatura} · ${r.max_tokens} tokens` : "Sin ruta configurada"}
                </Typography>
              </Box>
              {r && <Chip size="small" color={r.activo ? "success" : "default"} label={r.activo ? "Activa" : "Inactiva"} />}
              {puede && (
                <Stack direction="row">
                  <Tooltip title={r ? "Editar" : "Configurar"}><IconButton onClick={() => setEditando(f.clave)}><Pencil size={17} /></IconButton></Tooltip>
                  {r && <Tooltip title="Eliminar"><IconButton color="error" onClick={() => confirm("¿Eliminar esta ruta?") && eliminar.mutate(r.id)}><Trash2 size={17} /></IconButton></Tooltip>}
                </Stack>
              )}
            </Stack>
          );
        })}
      </Stack>
      {fun && <RutaDialog key={fun.clave} funcion={fun.clave} nombre={fun.nombre} ruta={rutas?.find((x) => x.funcion === fun.clave)} proveedores={provs ?? []} onClose={() => setEditando(null)} />}
    </Box>
  );
}
