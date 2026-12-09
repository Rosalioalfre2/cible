"use client";

import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Alert, Autocomplete, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Skeleton, Stack, TextField } from "@mui/material";
import { parseApiError } from "@/utils/apiError";
import { useAccionCampana, useAudiencia, useCanales, useCrearCampana, useEtiquetas, usePlantillas } from "./api";

const schema = z.object({
  nombre: z.string().trim().min(1, "Indica un nombre."),
  canal: z.string().min(1, "Elige un canal."),
  plantilla: z.string(),
  mensaje: z.string(),
  etiquetas: z.array(z.number()),
  etiquetas_excluir: z.array(z.number()),
  plantilla_b: z.string(),
  porcentaje_b: z.number().min(0, "Entre 0 y 100.").max(100, "Entre 0 y 100."),
  hora_envio_local: z.string(),
  programada_en: z.string(),
}).refine((v) => v.plantilla || v.mensaje.trim(), { path: ["mensaje"], message: "Indica una plantilla o un mensaje." });
type Form = z.infer<typeof schema>;

export function CampanaDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const canales = useCanales();
  const plantillas = usePlantillas();
  const etiquetas = useEtiquetas();
  const crear = useCrearCampana();
  const accion = useAccionCampana();
  const { register, control, handleSubmit, watch, reset, setError, formState: { errors } } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: { nombre: "", canal: "", plantilla: "", mensaje: "", etiquetas: [], etiquetas_excluir: [], plantilla_b: "", porcentaje_b: 50, hora_envio_local: "", programada_en: "" },
  });
  const canal = watch("canal");
  const incluir = watch("etiquetas");
  const excluir = watch("etiquetas_excluir");
  const plantillaA = watch("plantilla");
  const audiencia = useAudiencia(incluir, excluir);
  const delCanal = (plantillas.data ?? []).filter((p) => String(p.canal) === canal);

  const cerrar = () => { reset(); onClose(); };
  const enviar = handleSubmit((v) =>
    crear.mutate(
      {
        nombre: v.nombre, canal: Number(v.canal), plantilla: v.plantilla ? Number(v.plantilla) : null,
        mensaje: v.mensaje, etiquetas: v.etiquetas, etiquetas_excluir: v.etiquetas_excluir,
        plantilla_b: v.plantilla_b ? Number(v.plantilla_b) : null, porcentaje_b: v.porcentaje_b,
        hora_envio_local: v.hora_envio_local || null,
        programada_en: v.programada_en ? new Date(v.programada_en).toISOString() : null,
      },
      {
        onSuccess: (c) => {
          if (v.programada_en) accion.mutate({ id: c.id, accion: "programar" });
          cerrar();
        },
        onError: (e) => {
          for (const [k, m] of Object.entries(parseApiError(e).fieldErrors)) if (k in v) setError(k as keyof Form, { message: m[0] });
        },
      },
    ),
  );

  return (
    <Dialog open={open} onClose={cerrar} fullWidth maxWidth="sm">
      <form onSubmit={enviar}>
        <DialogTitle>Nueva campaña</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <TextField label="Nombre" {...register("nombre")} error={!!errors.nombre} helperText={errors.nombre?.message} />
            <Controller name="canal" control={control} render={({ field }) => (
              <TextField select label="Canal" {...field} error={!!errors.canal} helperText={errors.canal?.message}>
                {(canales.data ?? []).map((c) => <MenuItem key={c.id} value={String(c.id)}>{c.nombre}</MenuItem>)}
              </TextField>
            )} />
            <Controller name="plantilla" control={control} render={({ field }) => (
              <TextField select label="Plantilla Meta (opcional)" {...field} disabled={!canal}>
                <MenuItem value="">Sin plantilla (mensaje libre)</MenuItem>
                {delCanal.map((p) => <MenuItem key={p.id} value={String(p.id)}>{p.nombre} ({p.idioma})</MenuItem>)}
              </TextField>
            )} />
            <TextField label="Mensaje" multiline minRows={3} {...register("mensaje")} error={!!errors.mensaje} helperText={errors.mensaje?.message} />
            <Controller name="etiquetas" control={control} render={({ field }) => (
              <Autocomplete multiple options={etiquetas.data ?? []} loading={etiquetas.isLoading} getOptionLabel={(o) => o.nombre}
                value={(etiquetas.data ?? []).filter((e) => field.value.includes(e.id))}
                onChange={(_, v) => field.onChange(v.map((e) => e.id))}
                renderValue={(v, getProps) => v.map((o, i) => <Chip size="small" label={o.nombre} {...getProps({ index: i })} key={o.id} />)}
                renderInput={(p) => <TextField {...p} label="Segmento: contactos con etiquetas" helperText="Sin etiquetas se envía a todos los contactos con opt-in." />} />
            )} />
            <Controller name="etiquetas_excluir" control={control} render={({ field }) => (
              <Autocomplete multiple options={(etiquetas.data ?? []).filter((e) => !incluir.includes(e.id))} loading={etiquetas.isLoading} getOptionLabel={(o) => o.nombre}
                value={(etiquetas.data ?? []).filter((e) => field.value.includes(e.id))}
                onChange={(_, v) => field.onChange(v.map((e) => e.id))}
                renderValue={(v, getProps) => v.map((o, i) => <Chip size="small" color="error" label={o.nombre} {...getProps({ index: i })} key={o.id} />)}
                renderInput={(p) => <TextField {...p} label="Excluir contactos con etiquetas" helperText={errors.etiquetas_excluir?.message} error={!!errors.etiquetas_excluir} />} />
            )} />
            {audiencia.isLoading ? <Skeleton variant="rounded" height={40} /> : audiencia.data && (
              <Alert severity="info">Audiencia: {audiencia.data.total} contactos · {audiencia.data.enviables} enviables · {audiencia.data.omitidos} omitidos (opt-out o sin teléfono).</Alert>
            )}
            <Controller name="plantilla_b" control={control} render={({ field }) => (
              <TextField select label="Plantilla variante B (prueba A/B, opcional)" {...field} disabled={!plantillaA}
                helperText={plantillaA ? "Compara resultados de A (plantilla elegida) contra B." : "Elige primero la plantilla A."}>
                <MenuItem value="">Sin prueba A/B</MenuItem>
                {delCanal.filter((p) => String(p.id) !== plantillaA).map((p) => <MenuItem key={p.id} value={String(p.id)}>{p.nombre} ({p.idioma})</MenuItem>)}
              </TextField>
            )} />
            {watch("plantilla_b") && (
              <TextField type="number" label="% de contactos que reciben B" slotProps={{ htmlInput: { min: 0, max: 100 } }}
                {...register("porcentaje_b", { valueAsNumber: true })} error={!!errors.porcentaje_b} helperText={errors.porcentaje_b?.message ?? "El reparto es fijo por contacto."} />
            )}
            <TextField label="Hora local de envío (opcional)" type="time" slotProps={{ inputLabel: { shrink: true } }} {...register("hora_envio_local")}
              helperText="Cada contacto la recibe a esa hora en su zona horaria (regla por país o la de la organización)." />
            <TextField label="Programar para (vacío = guardar borrador)" type="datetime-local" slotProps={{ inputLabel: { shrink: true } }} {...register("programada_en")} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={cerrar}>Cancelar</Button>
          <Button type="submit" variant="contained" disabled={crear.isPending}>Crear</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
