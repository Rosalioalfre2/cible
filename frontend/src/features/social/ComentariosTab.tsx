"use client";

import { useState } from "react";
import { Box, Chip, IconButton, MenuItem, Skeleton, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Tooltip, Typography } from "@mui/material";
import { Eye, EyeOff, MessageSquareReply, Trash2 } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDateTime } from "@/utils/format";
import { PERMISOS } from "@/utils/permisos";
import { type Comentario, type FiltroComentarios, useCanalesSociales, useComentarios, useModerar } from "./api";
import { ESTADO_COMENTARIO } from "./estado";
import { ReglasPanel } from "./ReglasPanel";
import { RespuestaDialog } from "./RespuestaDialog";

export function ComentariosTab() {
  const [f, setF] = useState<FiltroComentarios>({ canal: "", estado: "", respondido: "", search: "" });
  const { data, isLoading } = useComentarios(f);
  const canales = useCanalesSociales();
  const moderar = useModerar();
  const tiene = useAuthStore((s) => s.hasPermission);
  const puede = tiene(PERMISOS.social.comentario.moderar);
  const [responder, setResponder] = useState<Comentario | null>(null);
  const set = (k: keyof FiltroComentarios) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  return (
    <Stack spacing={3}>
      <Box>
        <Stack direction="row" spacing={1.5} sx={{ mb: 2, flexWrap: "wrap", gap: 1.5 }}>
          <TextField size="small" label="Buscar texto" value={f.search} onChange={set("search")} />
          <TextField select size="small" label="Canal" value={f.canal} onChange={set("canal")} sx={{ minWidth: 180 }}>
            <MenuItem value="">Todos</MenuItem>
            {(canales.data ?? []).map((c) => <MenuItem key={c.id} value={String(c.id)}>{c.nombre}</MenuItem>)}
          </TextField>
          <TextField select size="small" label="Estado" value={f.estado} onChange={set("estado")} sx={{ minWidth: 140 }}>
            <MenuItem value="">Todos</MenuItem>
            {Object.entries(ESTADO_COMENTARIO).map(([k, v]) => <MenuItem key={k} value={k}>{v.label}</MenuItem>)}
          </TextField>
          <TextField select size="small" label="Respuesta" value={f.respondido} onChange={set("respondido")} sx={{ minWidth: 140 }}>
            <MenuItem value="">Todos</MenuItem><MenuItem value="true">Respondidos</MenuItem><MenuItem value="false">Sin responder</MenuItem>
          </TextField>
        </Stack>
        {isLoading ? <Skeleton variant="rounded" height={220} /> : !data?.length ? (
          <Typography color="text.secondary">No hay comentarios con estos filtros. Llegan desde los webhooks de Meta (feed / comments).</Typography>
        ) : (
          <Table size="small">
            <TableHead><TableRow><TableCell>Autor</TableCell><TableCell>Comentario</TableCell><TableCell>Canal</TableCell><TableCell>Estado</TableCell><TableCell>Fecha</TableCell><TableCell>Automatización</TableCell>{puede && <TableCell align="right">Moderar</TableCell>}</TableRow></TableHead>
            <TableBody>
              {data.map((c) => {
                const e = ESTADO_COMENTARIO[c.estado];
                const activo = c.estado !== "eliminado";
                return (
                  <TableRow key={c.id}>
                    <TableCell>{c.autor_nombre || "—"}</TableCell>
                    <TableCell sx={{ maxWidth: 360 }}>
                      <Typography variant="body2">{c.texto}</Typography>
                      {c.respuesta_texto && <Typography variant="caption" color="text.secondary">Respuesta: {c.respuesta_texto}</Typography>}
                    </TableCell>
                    <TableCell>{c.canal_nombre}</TableCell>
                    <TableCell><Chip size="small" label={e.label} color={e.color} /></TableCell>
                    <TableCell>{formatDateTime(c.comentado_en)}</TableCell>
                    <TableCell>
                      {c.regla_nombre && <Chip size="small" variant="outlined" label={c.regla_nombre} sx={{ mr: 0.5 }} />}
                      {c.dm_enviado_en && <Chip size="small" variant="outlined" color="info" label="DM enviado" />}
                    </TableCell>
                    {puede && (
                      <TableCell align="right">
                        {activo && <>
                          <Tooltip title="Responder"><span><IconButton size="small" aria-label="Responder" onClick={() => setResponder(c)}><MessageSquareReply size={16} /></IconButton></span></Tooltip>
                          {c.estado === "oculto"
                            ? <Tooltip title="Mostrar"><span><IconButton size="small" aria-label="Mostrar" disabled={moderar.isPending} onClick={() => moderar.mutate({ id: c.id, accion: "mostrar" })}><Eye size={16} /></IconButton></span></Tooltip>
                            : <Tooltip title="Ocultar"><span><IconButton size="small" aria-label="Ocultar" disabled={moderar.isPending} onClick={() => moderar.mutate({ id: c.id, accion: "ocultar" })}><EyeOff size={16} /></IconButton></span></Tooltip>}
                          <Tooltip title="Eliminar"><span><IconButton size="small" color="error" aria-label="Eliminar" disabled={moderar.isPending}
                            onClick={() => { if (window.confirm("¿Eliminar este comentario en la red social? No se puede deshacer.")) moderar.mutate({ id: c.id, accion: "eliminar" }); }}><Trash2 size={16} /></IconButton></span></Tooltip>
                        </>}
                      </TableCell>
                    )}
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
      </Box>
      {tiene(PERMISOS.social.regla.ver) && <ReglasPanel />}
      <RespuestaDialog comentario={responder} onClose={() => setResponder(null)} />
    </Stack>
  );
}

