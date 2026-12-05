"use client";

import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, IconButton, Skeleton, Switch, TextField, Tooltip, Typography } from "@mui/material";
import { Stack } from "./Stack";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { formatDateTime } from "@/utils/format";
import { parseApiError } from "@/utils/apiError";
import { unwrap, useAccion, usePrompts, type Prompt } from "./api";

const esquema = z.object({
  clave: z.string().trim().min(1, "La clave es obligatoria.").regex(/^[-a-zA-Z0-9_]+$/, "Solo letras, números, guiones y guion bajo."),
  nombre: z.string().trim().min(1, "El nombre es obligatorio."),
  contenido: z.string().trim().min(1, "El contenido es obligatorio."),
  activo: z.boolean(),
});
type Form = z.infer<typeof esquema>;

function PromptDialog({ prompt, onClose }: { prompt: Prompt | null; onClose: () => void }) {
  const { register, control, handleSubmit, setError, formState: { errors } } = useForm<Form>({
    resolver: zodResolver(esquema),
    defaultValues: { clave: prompt?.clave ?? "", nombre: prompt?.nombre ?? "", contenido: prompt?.contenido ?? "", activo: prompt?.activo ?? true },
  });
  const guardar = useAccion((body: Form) => prompt
    ? unwrap(apiClient.PATCH("/api/ia/prompts/{id}/", { params: { path: { id: prompt.id } }, body }))
    : unwrap(apiClient.POST("/api/ia/prompts/", { body })),
  { ok: "Prompt guardado.", error: "No se pudo guardar el prompt.", invalidar: ["prompts"] });
  const enviar = handleSubmit((v) => guardar.mutate(v, {
    onSuccess: onClose,
    onError: (e) => Object.entries(parseApiError(e).fieldErrors).forEach(([k, m]) => k in v && setError(k as keyof Form, { message: m[0] })),
  }));
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <form onSubmit={enviar}>
        <DialogTitle>{prompt ? "Editar prompt" : "Nuevo prompt"}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Stack direction="row" spacing={1}>
              <TextField fullWidth label="Clave" {...register("clave")} error={!!errors.clave} helperText={errors.clave?.message} />
              <TextField fullWidth label="Nombre" {...register("nombre")} error={!!errors.nombre} helperText={errors.nombre?.message} />
            </Stack>
            <TextField label="Contenido" multiline minRows={8} {...register("contenido")} error={!!errors.contenido} helperText={errors.contenido?.message ?? "Puedes usar variables entre llaves, p. ej. {nombre}."} />
            <Controller control={control} name="activo" render={({ field }) => (
              <FormControlLabel control={<Switch checked={field.value} onChange={field.onChange} />} label="Activo" />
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

export function PromptsTab() {
  const { data, isLoading } = usePrompts();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.ia.proveedor.gestionar);
  const [editando, setEditando] = useState<Prompt | "nuevo" | null>(null);
  const eliminar = useAccion((id: number) => unwrap(apiClient.DELETE("/api/ia/prompts/{id}/", { params: { path: { id } } })),
    { ok: "Prompt eliminado.", error: "No se pudo eliminar el prompt.", invalidar: ["prompts"] });
  if (isLoading) return <Skeleton variant="rounded" height={180} />;
  return (
    <Box>
      {puede && <Stack alignItems="flex-end" sx={{ mb: 2 }}><Button variant="contained" startIcon={<Plus size={16} />} onClick={() => setEditando("nuevo")}>Nuevo prompt</Button></Stack>}
      {!data?.length && <Typography color="text.secondary">No hay prompts definidos.</Typography>}
      <Stack spacing={1.5}>
        {data?.map((p) => (
          <Stack key={p.id} direction="row" spacing={1.5} alignItems="center" sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Typography sx={{ fontWeight: 700 }}>{p.nombre} <code style={{ fontSize: 12 }}>{p.clave}</code></Typography>
              <Typography variant="body2" color="text.secondary" noWrap>{p.contenido}</Typography>
              <Typography variant="caption" color="text.secondary">Actualizado {formatDateTime(p.actualizado_en)}</Typography>
            </Box>
            <Chip size="small" color={p.activo ? "success" : "default"} label={p.activo ? "Activo" : "Inactivo"} />
            {puede && (
              <>
                <Tooltip title="Editar"><IconButton onClick={() => setEditando(p)}><Pencil size={17} /></IconButton></Tooltip>
                <Tooltip title="Eliminar"><IconButton color="error" onClick={() => confirm(`¿Eliminar el prompt «${p.nombre}»?`) && eliminar.mutate(p.id)}><Trash2 size={17} /></IconButton></Tooltip>
              </>
            )}
          </Stack>
        ))}
      </Stack>
      {editando && <PromptDialog key={editando === "nuevo" ? "n" : editando.id} prompt={editando === "nuevo" ? null : editando} onClose={() => setEditando(null)} />}
    </Box>
  );
}
