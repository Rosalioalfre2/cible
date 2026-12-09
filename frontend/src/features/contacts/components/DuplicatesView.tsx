"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Box, Button, Card, CardContent, Chip, Radio, Skeleton, Typography } from "@mui/material";
import { GitMerge } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import { parseApiError } from "@/utils/apiError";
import { formatDateTime } from "@/utils/format";
import { getDuplicateGroups, mergeContacts } from "../api";
import type { DuplicateGroup } from "../types";

function Grupo({ g }: { g: DuplicateGroup }) {
  const qc = useQueryClient();
  const [principal, setPrincipal] = useState(g.contactos[0].id);
  const fusionar = useMutation({
    mutationFn: () => mergeContacts(principal, g.contactos.map((c) => c.id).filter((id) => id !== principal)),
    onSuccess: () => {
      notifySuccess("Contactos fusionados. Los duplicados quedaron archivados.");
      qc.invalidateQueries({ queryKey: ["contacts"] });
    },
    onError: (e) => notifyError(e, "No se pudo fusionar los contactos."),
  });
  return (
    <Card variant="outlined">
      <CardContent sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
        <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
          <Typography variant="subtitle2" sx={{ fontWeight: 750 }}>Coinciden por:</Typography>
          {g.coincide_por.map((m) => <Chip key={m} size="small" label={m === "telefono" ? "Teléfono" : "Correo"} />)}
        </Box>
        {g.contactos.map((c) => (
          <Box key={c.id} sx={{ display: "flex", alignItems: "center", gap: 1 }}>
            <Radio checked={principal === c.id} onChange={() => setPrincipal(c.id)} slotProps={{ input: { "aria-label": `Conservar a ${c.nombre_completo}` } }} />
            <Box>
              <Typography variant="body2" sx={{ fontWeight: 600 }}>{c.nombre_completo}</Typography>
              <Typography variant="caption" color="text.secondary">
                {[c.telefono, c.whatsapp_id, c.correo].filter(Boolean).join(" · ") || "Sin datos de contacto"} · creado {formatDateTime(c.creado_en)}
              </Typography>
            </Box>
          </Box>
        ))}
        <Typography variant="caption" color="text.secondary">
          El contacto marcado se conserva; conversaciones, casos, etiquetas y campos de los demás se unen a él. Si alguno tiene baja (opt-out), se mantiene.
        </Typography>
        <Box>
          <Button variant="contained" size="small" startIcon={<GitMerge size={15} />} disabled={fusionar.isPending} onClick={() => fusionar.mutate()}>
            Fusionar grupo
          </Button>
        </Box>
      </CardContent>
    </Card>
  );
}

export function DuplicatesView() {
  const { data, isLoading, error } = useQuery({ queryKey: ["contacts", "duplicados"], queryFn: getDuplicateGroups });
  return (
    <Box sx={{ maxWidth: 900, mx: "auto", display: "flex", flexDirection: "column", gap: 2 }}>
      <Typography variant="h5" sx={{ fontWeight: 800 }}>Contactos duplicados</Typography>
      <Typography variant="body2" color="text.secondary">Contactos activos con el mismo teléfono (normalizado) o correo.</Typography>
      {isLoading && <Skeleton variant="rounded" height={160} />}
      {error && <Alert severity="error">{parseApiError(error, "No se pudieron cargar los duplicados.").message}</Alert>}
      {data?.length === 0 && <Alert severity="success">No hay duplicados por revisar.</Alert>}
      {data?.map((g) => <Grupo key={g.contactos.map((c) => c.id).join("-")} g={g} />)}
    </Box>
  );
}
