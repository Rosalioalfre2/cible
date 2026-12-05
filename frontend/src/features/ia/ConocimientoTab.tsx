"use client";

import { useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, Skeleton, TextField, Tooltip, Typography } from "@mui/material";
import { Stack } from "./Stack";
import { Pencil, Plus, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { formatDateTime } from "@/utils/format";
import { notifyError, notifyWarning } from "@/utils/notify";
import { unwrap, useAccion, useDocumentos, type Documento } from "./api";

const MAX_BYTES = 2 * 1024 * 1024;
const esquema = z.object({
  titulo: z.string().trim().min(1, "El título es obligatorio.").max(200),
  fuente: z.string().trim().max(300),
  contenido: z.string().trim().min(1, "El contenido es obligatorio."),
});
type Form = z.infer<typeof esquema>;

function DocDialog({ doc, onClose }: { doc: Documento | null; onClose: () => void }) {
  const { register, handleSubmit, setValue, formState: { errors } } = useForm<Form>({
    resolver: zodResolver(esquema),
    defaultValues: { titulo: doc?.titulo ?? "", fuente: doc?.fuente ?? "", contenido: doc?.contenido ?? "" },
  });
  const input = useRef<HTMLInputElement>(null);
  const guardar = useAccion((body: Form) => doc
    ? unwrap(apiClient.PATCH("/api/ia/conocimiento/{id}/", { params: { path: { id: doc.id } }, body }))
    : unwrap(apiClient.POST("/api/ia/conocimiento/", { body })),
  { ok: "Documento guardado e indexado.", error: "No se pudo guardar el documento.", invalidar: ["conocimiento"] });

  const subir = async (f?: File) => {
    if (!f) return;
    if (f.size > MAX_BYTES) return notifyWarning("El archivo supera 2 MB.");
    if (!/\.(txt|md|csv|json|html?)$/i.test(f.name) && !f.type.startsWith("text/")) return notifyWarning("Sube un archivo de texto (.txt, .md, .csv, .json).");
    setValue("contenido", await f.text(), { shouldValidate: true });
    setValue("fuente", f.name);
    setValue("titulo", f.name.replace(/\.[^.]+$/, ""), { shouldValidate: true });
  };

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="md">
      <form onSubmit={handleSubmit((v) => guardar.mutate(v, { onSuccess: onClose }))}>
        <DialogTitle>{doc ? "Editar documento" : "Nuevo documento"}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Box>
              <input ref={input} type="file" hidden accept=".txt,.md,.csv,.json,.html,text/*" onChange={(e) => { subir(e.target.files?.[0]).catch((er) => notifyError(er)); e.target.value = ""; }} />
              <Button startIcon={<Upload size={16} />} variant="outlined" onClick={() => input.current?.click()}>Subir archivo de texto</Button>
            </Box>
            <TextField label="Título" {...register("titulo")} error={!!errors.titulo} helperText={errors.titulo?.message} />
            <TextField label="Fuente" {...register("fuente")} />
            <TextField label="Contenido" multiline minRows={10} maxRows={20} {...register("contenido")} error={!!errors.contenido} helperText={errors.contenido?.message ?? "Se divide en fragmentos y se indexa al guardar."} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancelar</Button>
          <Button type="submit" variant="contained" disabled={guardar.isPending}>{guardar.isPending ? "Indexando…" : "Guardar"}</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

interface Hallazgo { documento_id: number; titulo: string; orden: number; texto: string; puntaje: number }

function Buscador() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Hallazgo[] | null>(null);
  const [cargando, setCargando] = useState(false);
  const buscar = async () => {
    setCargando(true);
    try {
      const d = (await unwrap(apiClient.POST("/api/ia/conocimiento/buscar/", { body: { consulta: q, k: 4 } }))) as unknown as { resultados: Hallazgo[] };
      setRes(d.resultados);
    } catch (e) {
      notifyError(e, "No se pudo consultar la base de conocimiento.");
    } finally {
      setCargando(false);
    }
  };
  return (
    <Box sx={{ mt: 3 }}>
      <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 1 }}>Probar búsqueda semántica</Typography>
      <Stack direction="row" spacing={1}>
        <TextField fullWidth size="small" label="Consulta" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && q.trim() && buscar()} />
        <Button variant="outlined" startIcon={<Search size={16} />} disabled={!q.trim() || cargando} onClick={buscar}>Buscar</Button>
      </Stack>
      {cargando && <Skeleton variant="rounded" height={80} sx={{ mt: 1 }} />}
      {res && !res.length && <Typography color="text.secondary" sx={{ mt: 1 }}>Sin resultados indexados.</Typography>}
      <Stack spacing={1} sx={{ mt: 1 }}>
        {res?.map((h) => (
          <Box key={`${h.documento_id}-${h.orden}`} sx={{ p: 1.5, border: 1, borderColor: "divider", borderRadius: 2 }}>
            <Typography variant="caption" color="text.secondary">{h.titulo} · fragmento {h.orden} · similitud {h.puntaje}</Typography>
            <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{h.texto}</Typography>
          </Box>
        ))}
      </Stack>
    </Box>
  );
}

const colorEstado = { indexado: "success", error: "error", pendiente: "warning" } as const;

export function ConocimientoTab() {
  const { data, isLoading } = useDocumentos();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const puede = hasPermission(PERMISOS.ia.conocimiento.gestionar);
  const [editando, setEditando] = useState<Documento | "nuevo" | null>(null);
  const eliminar = useAccion((id: number) => unwrap(apiClient.DELETE("/api/ia/conocimiento/{id}/", { params: { path: { id } } })),
    { ok: "Documento eliminado.", error: "No se pudo eliminar el documento.", invalidar: ["conocimiento"] });
  const reindexar = useAccion((id: number) => unwrap(apiClient.POST("/api/ia/conocimiento/{id}/reindexar/", { params: { path: { id } } })),
    { ok: "Reindexación terminada.", error: "No se pudo reindexar.", invalidar: ["conocimiento"] });

  if (!hasPermission(PERMISOS.ia.conocimiento.ver)) return <Typography color="text.secondary">No tienes permiso para ver la base de conocimiento.</Typography>;
  if (isLoading) return <Skeleton variant="rounded" height={180} />;
  return (
    <Box>
      {puede && <Stack alignItems="flex-end" sx={{ mb: 2 }}><Button variant="contained" startIcon={<Plus size={16} />} onClick={() => setEditando("nuevo")}>Nuevo documento</Button></Stack>}
      {!data?.length && <Typography color="text.secondary">La base de conocimiento está vacía.</Typography>}
      <Stack spacing={1.5}>
        {data?.map((d) => (
          <Stack key={d.id} direction="row" spacing={1.5} alignItems="center" sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Typography sx={{ fontWeight: 700 }} noWrap>{d.titulo}</Typography>
              <Typography variant="body2" color="text.secondary" noWrap>
                {d.fuente || "Sin fuente"} · {d.fragmentos_count} fragmentos · {formatDateTime(d.actualizado_en)}
              </Typography>
              {d.error && <Typography variant="caption" color="error">{d.error}</Typography>}
            </Box>
            <Chip size="small" color={colorEstado[d.estado as keyof typeof colorEstado] ?? "default"} label={String(d.estado)} />
            {puede && (
              <>
                <Tooltip title="Reindexar"><span><IconButton disabled={reindexar.isPending} onClick={() => reindexar.mutate(d.id)}><RefreshCw size={17} /></IconButton></span></Tooltip>
                <Tooltip title="Editar"><IconButton onClick={() => setEditando(d)}><Pencil size={17} /></IconButton></Tooltip>
                <Tooltip title="Eliminar"><IconButton color="error" onClick={() => confirm(`¿Eliminar «${d.titulo}»?`) && eliminar.mutate(d.id)}><Trash2 size={17} /></IconButton></Tooltip>
              </>
            )}
          </Stack>
        ))}
      </Stack>
      <Buscador />
      {editando && <DocDialog key={editando === "nuevo" ? "n" : editando.id} doc={editando === "nuevo" ? null : editando} onClose={() => setEditando(null)} />}
    </Box>
  );
}
