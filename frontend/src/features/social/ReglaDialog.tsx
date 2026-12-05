"use client";

import { useEffect } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, MenuItem, Stack, Switch, TextField } from "@mui/material";
import { parseApiError } from "@/utils/apiError";
import { type Regla, useCanalesSociales, useGuardarRegla } from "./api";

const schema = z.object({
  nombre: z.string().trim().min(1, "Indica un nombre."),
  canal: z.string(),
  palabras: z.string(),
  accion: z.enum(["ninguna", "responder", "ocultar"]),
  respuesta_texto: z.string(),
  enviar_dm: z.boolean(),
  dm_texto: z.string(),
  prioridad: z.number().int().min(0, "Mínimo 0.").max(32767),
  cooldown_horas: z.number().int().min(0, "Mínimo 0.").max(32767),
  activa: z.boolean(),
}).refine((v) => v.accion !== "responder" || v.respuesta_texto.trim(), { path: ["respuesta_texto"], message: "Escribe el texto de la respuesta." })
  .refine((v) => !v.enviar_dm || v.dm_texto.trim(), { path: ["dm_texto"], message: "Escribe el mensaje directo." });
type Form = z.infer<typeof schema>;

const VACIO: Form = { nombre: "", canal: "", palabras: "", accion: "responder", respuesta_texto: "", enviar_dm: false, dm_texto: "", prioridad: 100, cooldown_horas: 24, activa: true };

export function ReglaDialog({ regla, onClose }: { regla: Regla | null | "nueva"; onClose: () => void }) {
  const canales = useCanalesSociales();
  const guardar = useGuardarRegla();
  const { register, control, handleSubmit, reset, watch, setError, formState: { errors } } = useForm<Form>({ resolver: zodResolver(schema), defaultValues: VACIO });
  const editar = regla && regla !== "nueva" ? regla : null;
  const accion = watch("accion");
  const dm = watch("enviar_dm");

  useEffect(() => {
    if (!regla) return;
    reset(editar ? {
      nombre: editar.nombre, canal: editar.canal ? String(editar.canal) : "", palabras: (editar.palabras_clave as string[]).join(", "),
      accion: editar.accion ?? "responder", respuesta_texto: editar.respuesta_texto ?? "", enviar_dm: editar.enviar_dm ?? false,
      dm_texto: editar.dm_texto ?? "", prioridad: editar.prioridad ?? 100, cooldown_horas: editar.cooldown_horas ?? 24, activa: editar.activa ?? true,
    } : VACIO);
  }, [regla, editar, reset]);

  const enviar = handleSubmit((v) =>
    guardar.mutate(
      {
        id: editar?.id,
        body: {
          nombre: v.nombre, canal: v.canal ? Number(v.canal) : null, palabras_clave: v.palabras.split(",").map((p) => p.trim()).filter(Boolean),
          accion: v.accion, respuesta_texto: v.respuesta_texto, enviar_dm: v.enviar_dm, dm_texto: v.dm_texto,
          prioridad: v.prioridad, cooldown_horas: v.cooldown_horas, activa: v.activa,
        },
      },
      {
        onSuccess: onClose,
        onError: (e) => {
          for (const [k, m] of Object.entries(parseApiError(e).fieldErrors)) if (k in v) setError(k as keyof Form, { message: m[0] });
        },
      },
    ),
  );

  return (
    <Dialog open={!!regla} onClose={onClose} fullWidth maxWidth="sm">
      <form onSubmit={enviar}>
        <DialogTitle>{editar ? "Editar regla" : "Nueva regla"}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <TextField label="Nombre" {...register("nombre")} error={!!errors.nombre} helperText={errors.nombre?.message} />
            <Controller name="canal" control={control} render={({ field }) => (
              <TextField select label="Canal" {...field}>
                <MenuItem value="">Todos los canales sociales</MenuItem>
                {(canales.data ?? []).map((c) => <MenuItem key={c.id} value={String(c.id)}>{c.nombre}</MenuItem>)}
              </TextField>
            )} />
            <TextField label="Palabras clave (separadas por coma)" {...register("palabras")} helperText="Vacío = aplica a todos los comentarios." />
            <Controller name="accion" control={control} render={({ field }) => (
              <TextField select label="Acción sobre el comentario" {...field}>
                <MenuItem value="responder">Responder en el comentario</MenuItem>
                <MenuItem value="ocultar">Ocultar comentario</MenuItem>
                <MenuItem value="ninguna">Ninguna (solo mensaje directo)</MenuItem>
              </TextField>
            )} />
            {accion === "responder" && <TextField label="Texto de la respuesta" multiline minRows={2} {...register("respuesta_texto")} error={!!errors.respuesta_texto} helperText={errors.respuesta_texto?.message} />}
            <Controller name="enviar_dm" control={control} render={({ field }) => (
              <FormControlLabel control={<Switch checked={field.value} onChange={(_, v) => field.onChange(v)} />} label="Enviar mensaje directo al autor (Comment-to-DM)" />
            )} />
            {dm && <TextField label="Mensaje directo" multiline minRows={2} {...register("dm_texto")} error={!!errors.dm_texto} helperText={errors.dm_texto?.message ?? "Meta permite una respuesta privada por comentario, dentro de 7 días."} />}
            <Stack direction="row" spacing={2}>
              <TextField label="Prioridad (menor = primero)" type="number" fullWidth {...register("prioridad", { valueAsNumber: true })} error={!!errors.prioridad} helperText={errors.prioridad?.message} />
              <TextField label="Espera por autor (horas)" type="number" fullWidth {...register("cooldown_horas", { valueAsNumber: true })} error={!!errors.cooldown_horas} helperText={errors.cooldown_horas?.message ?? "Anti-spam."} />
            </Stack>
            <Controller name="activa" control={control} render={({ field }) => (
              <FormControlLabel control={<Switch checked={field.value} onChange={(_, v) => field.onChange(v)} />} label="Regla activa" />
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
