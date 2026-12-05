"use client";

import { useState } from "react";
import { Box, Button, Chip, MenuItem, Skeleton, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from "@mui/material";
import { RefreshCw } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDateTime } from "@/utils/format";
import { notifyInfo } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import { useCanales, usePlantillas, useSincronizar } from "./api";

export function PlantillasTab() {
  const { data, isLoading } = usePlantillas();
  const canales = useCanales();
  const sync = useSincronizar();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.campanas.campana.gestionar);
  const [canal, setCanal] = useState("");
  const cloud = (canales.data ?? []).filter((c) => c.tipo === "whatsapp_cloud");

  return (
    <Box>
      {puede && (
        <Box sx={{ display: "flex", gap: 1.5, mb: 2, flexWrap: "wrap" }}>
          <TextField select size="small" label="Canal WhatsApp Cloud" value={canal} onChange={(e) => setCanal(e.target.value)} sx={{ minWidth: 260 }}
            helperText={!canales.isLoading && !cloud.length ? "No hay canales WhatsApp Cloud." : undefined}>
            {cloud.map((c) => <MenuItem key={c.id} value={String(c.id)}>{c.nombre}</MenuItem>)}
          </TextField>
          <Button variant="contained" startIcon={<RefreshCw size={16} />} disabled={!canal || sync.isPending}
            onClick={() => sync.mutate(Number(canal), { onSuccess: (r) => notifyInfo(`Creadas: ${r.creadas}, actualizadas: ${r.actualizadas}.`) })}>
            {sync.isPending ? "Sincronizando…" : "Sincronizar con Meta"}
          </Button>
        </Box>
      )}
      {isLoading ? <Skeleton variant="rounded" height={180} /> : !data?.length ? (
        <Typography color="text.secondary">Aún no hay plantillas. Sincroniza un canal para traerlas de Meta.</Typography>
      ) : (
        <Table size="small">
          <TableHead><TableRow><TableCell>Nombre</TableCell><TableCell>Idioma</TableCell><TableCell>Categoría</TableCell><TableCell>Estado</TableCell><TableCell>Cuerpo</TableCell><TableCell>Sincronizada</TableCell></TableRow></TableHead>
          <TableBody>
            {data.map((t) => (
              <TableRow key={t.id}>
                <TableCell>{t.nombre}</TableCell><TableCell>{t.idioma}</TableCell><TableCell>{t.categoria}</TableCell>
                <TableCell><Chip size="small" label={t.estado} color={t.estado === "APPROVED" ? "success" : "default"} /></TableCell>
                <TableCell sx={{ maxWidth: 360 }}><Typography variant="body2" noWrap title={t.cuerpo}>{t.cuerpo}</Typography></TableCell>
                <TableCell>{formatDateTime(t.sincronizada_en)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Box>
  );
}
