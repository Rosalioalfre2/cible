"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, FormControlLabel, MenuItem, Skeleton, Stack, Switch, TextField } from "@mui/material";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import type { components } from "@/types/crm.api";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import { usePlantillas } from "./api";

type Cfg = components["schemas"]["CsatSettings"] & { tipo?: "csat" | "nps" };
const KEY = ["campanas", "csat-config"];

export function CsatConfig() {
  const qc = useQueryClient();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.campanas.campana.gestionar);
  const plantillas = usePlantillas();
  const { data, isLoading } = useQuery({
    queryKey: KEY,
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/campanas/csat/configuracion/");
      if (error || !data) throw error;
      return data as Cfg;
    },
  });
  const [cambios, setCambios] = useState<Partial<Cfg>>({});
  const form = data ? { ...data, ...cambios } : null;

  const guardar = useMutation({
    mutationFn: async (body: Cfg) => {
      const { data, error } = await apiClient.PUT("/api/campanas/csat/configuracion/", { body: body as never });
      if (error) throw error;
      return data;
    },
    onSuccess: () => { notifySuccess("Encuesta CSAT guardada."); qc.invalidateQueries({ queryKey: KEY }); setCambios({}); },
    onError: (e) => notifyError(e),
  });

  if (isLoading || !form) return <Skeleton variant="rounded" height={260} />;
  const set = (p: Partial<Cfg>) => setCambios({ ...cambios, ...p });
  return (
    <Stack spacing={2.5} sx={{ maxWidth: 640 }}>
      <FormControlLabel
        control={<Switch checked={form.activa} disabled={!puede} onChange={(e) => set({ activa: e.target.checked })} />}
        label="Enviar encuesta al cerrar una conversación"
      />
      <TextField select label="Tipo de encuesta" value={form.tipo ?? "csat"} disabled={!puede} onChange={(e) => set({ tipo: e.target.value as "csat" | "nps" })}>
        <MenuItem value="csat">CSAT (calificación de 1 a 5)</MenuItem>
        <MenuItem value="nps">NPS (recomendación de 0 a 10)</MenuItem>
      </TextField>
      <TextField label={`Texto de la pregunta (${form.tipo === "nps" ? "0 a 10" : "1 a 5"})`} multiline minRows={3} value={form.texto} disabled={!puede} onChange={(e) => set({ texto: e.target.value })} />
      <TextField select label="Plantilla de WhatsApp (opcional, fuera de la ventana de 24 h)" value={form.plantilla ?? ""} disabled={!puede}
        onChange={(e) => set({ plantilla: e.target.value === "" ? null : Number(e.target.value) })}>
        <MenuItem value="">Sin plantilla (texto libre)</MenuItem>
        {plantillas.data?.map((p) => <MenuItem key={p.id} value={p.id}>{p.nombre} ({p.idioma})</MenuItem>)}
      </TextField>
      <TextField type="number" label="Vigencia de la encuesta (horas)" value={form.horas_vigencia} disabled={!puede}
        onChange={(e) => set({ horas_vigencia: Number(e.target.value) })} slotProps={{ htmlInput: { min: 1, max: 720 } }} />
      {puede && <Button variant="contained" sx={{ alignSelf: "flex-start" }} disabled={guardar.isPending} onClick={() => {
        // Al cambiar de tipo sin editar el texto, el servidor pone el texto predeterminado del nuevo tipo.
        const { texto, ...resto } = form;
        guardar.mutate(cambios.tipo && cambios.texto === undefined ? (resto as Cfg) : form);
      }}>Guardar</Button>}
    </Stack>
  );
}
