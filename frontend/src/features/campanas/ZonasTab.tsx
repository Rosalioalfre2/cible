"use client";

import { useState } from "react";
import { Autocomplete, Box, Button, IconButton, Skeleton, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from "@mui/material";
import { Trash2 } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { parseApiError } from "@/utils/apiError";
import { PERMISOS } from "@/utils/permisos";
import { useCrearZona, useEliminarZona, useZonas } from "./api";

// Lista de zonas IANA del propio navegador (no se hardcodea ningún catálogo).
const ZONAS: string[] = typeof Intl !== "undefined" && "supportedValuesOf" in Intl ? (Intl as unknown as { supportedValuesOf: (k: string) => string[] }).supportedValuesOf("timeZone") : [];

export function ZonasTab() {
  const { data, isLoading } = useZonas();
  const crear = useCrearZona();
  const borrar = useEliminarZona();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.campanas.campana.gestionar);
  const [pais, setPais] = useState("");
  const [zona, setZona] = useState<string | null>(null);
  const errores = crear.error ? parseApiError(crear.error).fieldErrors : {};

  return (
    <Box>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Reglas país → zona horaria para enviar campañas a la hora local del contacto. Sin regla se usa la zona de la organización.
      </Typography>
      {puede && (
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} sx={{ mb: 2 }}>
          <TextField size="small" label="País (como figura en el contacto)" value={pais} onChange={(e) => setPais(e.target.value)} error={!!errores.pais} helperText={errores.pais?.[0]} />
          <Autocomplete size="small" sx={{ minWidth: 260 }} options={ZONAS} value={zona} onChange={(_, v) => setZona(v)} freeSolo
            renderInput={(p) => <TextField {...p} label="Zona horaria" error={!!errores.zona_horaria} helperText={errores.zona_horaria?.[0]} />} />
          <Button variant="contained" disabled={!pais.trim() || !zona || crear.isPending}
            onClick={() => crear.mutate({ pais, zona_horaria: zona! }, { onSuccess: () => { setPais(""); setZona(null); } })}>Agregar</Button>
        </Stack>
      )}
      {isLoading ? <Skeleton variant="rounded" height={160} /> : !data?.length ? (
        <Typography color="text.secondary">Sin reglas: todos los contactos usan la zona de la organización.</Typography>
      ) : (
        <Table size="small">
          <TableHead><TableRow><TableCell>País</TableCell><TableCell>Zona horaria</TableCell><TableCell align="right" /></TableRow></TableHead>
          <TableBody>
            {data.map((r) => (
              <TableRow key={r.id}>
                <TableCell>{r.pais}</TableCell><TableCell>{r.zona_horaria}</TableCell>
                <TableCell align="right">{puede && <IconButton size="small" aria-label="Eliminar regla" disabled={borrar.isPending} onClick={() => borrar.mutate(r.id)}><Trash2 size={16} /></IconButton>}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Box>
  );
}
