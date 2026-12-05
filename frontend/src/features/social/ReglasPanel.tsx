"use client";

import { useState } from "react";
import { Box, Button, Chip, IconButton, Skeleton, Table, TableBody, TableCell, TableHead, TableRow, Tooltip, Typography } from "@mui/material";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { type Regla, useCanalesSociales, useEliminarRegla, useReglas } from "./api";
import { ReglaDialog } from "./ReglaDialog";

const ACCION = { ninguna: "Solo DM", responder: "Responder", ocultar: "Ocultar" } as const;

export function ReglasPanel() {
  const { data, isLoading } = useReglas(true);
  const canales = useCanalesSociales();
  const eliminar = useEliminarRegla();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.social.regla.gestionar);
  const [editando, setEditando] = useState<Regla | null | "nueva">(null);
  const canal = (id: number | null | undefined) => (id ? canales.data?.find((c) => c.id === id)?.nombre ?? `#${id}` : "Todos");

  return (
    <Box>
      <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", mb: 1 }}>
        <Box>
          <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>Reglas automáticas</Typography>
          <Typography variant="caption" color="text.secondary">Respuesta automática y Comment-to-DM. La primera regla que coincide (por prioridad) se aplica.</Typography>
        </Box>
        {puede && <Button variant="outlined" startIcon={<Plus size={16} />} onClick={() => setEditando("nueva")}>Nueva regla</Button>}
      </Box>
      {isLoading ? <Skeleton variant="rounded" height={120} /> : !data?.length ? (
        <Typography color="text.secondary">Aún no hay reglas.</Typography>
      ) : (
        <Table size="small">
          <TableHead><TableRow><TableCell>Nombre</TableCell><TableCell>Canal</TableCell><TableCell>Palabras clave</TableCell><TableCell>Acción</TableCell><TableCell>DM</TableCell><TableCell>Estado</TableCell>{puede && <TableCell align="right">Acciones</TableCell>}</TableRow></TableHead>
          <TableBody>
            {data.map((r) => (
              <TableRow key={r.id}>
                <TableCell>{r.nombre}</TableCell>
                <TableCell>{canal(r.canal)}</TableCell>
                <TableCell>{(r.palabras_clave as string[]).length ? (r.palabras_clave as string[]).join(", ") : "Todos los comentarios"}</TableCell>
                <TableCell>{ACCION[r.accion ?? "responder"]}</TableCell>
                <TableCell>{r.enviar_dm ? "Sí" : "No"}</TableCell>
                <TableCell><Chip size="small" label={r.activa ? "Activa" : "Inactiva"} color={r.activa ? "success" : "default"} /></TableCell>
                {puede && (
                  <TableCell align="right">
                    <Tooltip title="Editar"><IconButton size="small" aria-label="Editar" onClick={() => setEditando(r)}><Pencil size={16} /></IconButton></Tooltip>
                    <Tooltip title="Eliminar"><span><IconButton size="small" color="error" aria-label="Eliminar" disabled={eliminar.isPending}
                      onClick={() => { if (window.confirm(`¿Eliminar la regla "${r.nombre}"?`)) eliminar.mutate(r.id); }}><Trash2 size={16} /></IconButton></span></Tooltip>
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <ReglaDialog regla={editando} onClose={() => setEditando(null)} />
    </Box>
  );
}
