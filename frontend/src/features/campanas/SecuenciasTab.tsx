"use client";

import { useState } from "react";
import { Controller, useFieldArray, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Box, Button, Card, CardContent, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, IconButton, MenuItem, Skeleton, Stack, Switch, TextField, Typography } from "@mui/material";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { type Secuencia, useCanales, useEliminarSecuencia, useGuardarSecuencia, usePlantillas, useSecuencias } from "./api";

const schema = z.object({
  nombre: z.string().trim().min(1, "Indica un nombre."),
  canal: z.string().min(1, "Elige un canal."),
  activa: z.boolean(),
  pasos: z.array(z.object({
    espera_horas: z.string().regex(/^\d+$/, "Número entero ≥ 0."),
    plantilla: z.string(),
    mensaje: z.string(),
  }).refine((p) => p.plantilla || p.mensaje.trim(), { path: ["mensaje"], message: "Plantilla o mensaje." })).min(1, "Agrega al menos un paso."),
});
type Form = z.infer<typeof schema>;
const PASO = { espera_horas: "24", plantilla: "", mensaje: "" };

function SecuenciaDialog({ inicial, onClose }: { inicial: Secuencia | null; onClose: () => void }) {
  const canales = useCanales();
  const plantillas = usePlantillas();
  const guardar = useGuardarSecuencia();
  const { register, control, handleSubmit, watch, formState: { errors } } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: inicial
      ? { nombre: inicial.nombre, canal: String(inicial.canal), activa: inicial.activa ?? true,
          pasos: inicial.pasos.map((p) => ({ espera_horas: String(p.espera_horas ?? 0), plantilla: p.plantilla ? String(p.plantilla) : "", mensaje: p.mensaje ?? "" })) }
      : { nombre: "", canal: "", activa: true, pasos: [PASO] },
  });
  const { fields, append, remove } = useFieldArray({ control, name: "pasos" });
  const canal = watch("canal");
  const delCanal = (plantillas.data ?? []).filter((p) => String(p.canal) === canal);

  const enviar = handleSubmit((v) =>
    guardar.mutate(
      { id: inicial?.id, body: { nombre: v.nombre, canal: Number(v.canal), activa: v.activa,
          pasos: v.pasos.map((p, i) => ({ orden: i + 1, espera_horas: Number(p.espera_horas), plantilla: p.plantilla ? Number(p.plantilla) : null, mensaje: p.mensaje })) } },
      { onSuccess: onClose },
    ),
  );

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <form onSubmit={enviar}>
        <DialogTitle>{inicial ? "Editar secuencia" : "Nueva secuencia Drip"}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <TextField label="Nombre" {...register("nombre")} error={!!errors.nombre} helperText={errors.nombre?.message} />
            <Controller name="canal" control={control} render={({ field }) => (
              <TextField select label="Canal" {...field} error={!!errors.canal} helperText={errors.canal?.message}>
                {(canales.data ?? []).map((c) => <MenuItem key={c.id} value={String(c.id)}>{c.nombre}</MenuItem>)}
              </TextField>
            )} />
            <Controller name="activa" control={control} render={({ field }) => <FormControlLabel control={<Switch checked={field.value} onChange={(_, v) => field.onChange(v)} />} label="Activa" />} />
            {fields.map((f, i) => (
              <Card key={f.id} variant="outlined"><CardContent>
                <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", mb: 1 }}>
                  <Typography variant="subtitle2">Paso {i + 1}</Typography>
                  <IconButton size="small" aria-label="Quitar paso" disabled={fields.length === 1} onClick={() => remove(i)}><Trash2 size={16} /></IconButton>
                </Box>
                <Stack spacing={1.5}>
                  <TextField size="small" label="Esperar (horas) desde el paso anterior" {...register(`pasos.${i}.espera_horas`)} error={!!errors.pasos?.[i]?.espera_horas} helperText={errors.pasos?.[i]?.espera_horas?.message} />
                  <Controller name={`pasos.${i}.plantilla`} control={control} render={({ field }) => (
                    <TextField select size="small" label="Plantilla (opcional)" {...field} disabled={!canal}>
                      <MenuItem value="">Sin plantilla</MenuItem>
                      {delCanal.map((p) => <MenuItem key={p.id} value={String(p.id)}>{p.nombre} ({p.idioma})</MenuItem>)}
                    </TextField>
                  )} />
                  <TextField size="small" label="Mensaje" multiline minRows={2} {...register(`pasos.${i}.mensaje`)} error={!!errors.pasos?.[i]?.mensaje} helperText={errors.pasos?.[i]?.mensaje?.message} />
                </Stack>
              </CardContent></Card>
            ))}
            {errors.pasos?.root && <Typography color="error" variant="caption">{errors.pasos.root.message}</Typography>}
            <Button startIcon={<Plus size={16} />} onClick={() => append(PASO)}>Agregar paso</Button>
          </Stack>
        </DialogContent>
        <DialogActions><Button onClick={onClose}>Cancelar</Button><Button type="submit" variant="contained" disabled={guardar.isPending}>Guardar</Button></DialogActions>
      </form>
    </Dialog>
  );
}

export function SecuenciasTab() {
  const { data, isLoading } = useSecuencias();
  const eliminar = useEliminarSecuencia();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.campanas.campana.gestionar);
  const [editando, setEditando] = useState<Secuencia | null | "nueva">(null);

  return (
    <Box>
      {puede && <Button variant="contained" startIcon={<Plus size={16} />} sx={{ mb: 2 }} onClick={() => setEditando("nueva")}>Nueva secuencia</Button>}
      {isLoading ? <Skeleton variant="rounded" height={140} /> : !data?.length ? (
        <Typography color="text.secondary">Aún no hay secuencias Drip.</Typography>
      ) : (
        <Stack spacing={1.5}>
          {data.map((s) => (
            <Card key={s.id} variant="outlined"><CardContent sx={{ display: "flex", alignItems: "center", gap: 2 }}>
              <Box sx={{ flex: 1 }}>
                <Typography sx={{ fontWeight: 700 }}>{s.nombre}</Typography>
                <Typography variant="body2" color="text.secondary">{s.pasos.length} paso(s) · espera total {s.pasos.reduce((a, p) => a + (p.espera_horas ?? 0), 0)} h</Typography>
              </Box>
              <Chip size="small" label={s.activa ? "Activa" : "Inactiva"} color={s.activa ? "success" : "default"} />
              {puede && <>
                <IconButton aria-label="Editar" onClick={() => setEditando(s)}><Pencil size={16} /></IconButton>
                <IconButton aria-label="Eliminar" disabled={eliminar.isPending} onClick={() => confirm(`¿Eliminar la secuencia "${s.nombre}"?`) && eliminar.mutate(s.id)}><Trash2 size={16} /></IconButton>
              </>}
            </CardContent></Card>
          ))}
        </Stack>
      )}
      {editando && <SecuenciaDialog inicial={editando === "nueva" ? null : editando} onClose={() => setEditando(null)} />}
    </Box>
  );
}
