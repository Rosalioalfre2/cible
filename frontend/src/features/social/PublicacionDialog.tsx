"use client";

import { useEffect, useState } from "react";
import { Alert, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, TextField, Typography } from "@mui/material";
import { formatDateTime, parseDateTime } from "@/utils/format";
import { parseApiError } from "@/utils/apiError";
import { notifyError } from "@/utils/notify";
import { type Publicacion, useAccionPublicacion, useCanalesSociales, useEliminarPublicacion, useGuardarPublicacion } from "./api";
import { EDITABLE, ESTADO_PUBLICACION } from "./estado";

interface Props { abierto: boolean; publicacion: Publicacion | null; fechaInicial: Date | null; puedeGestionar: boolean; onClose: () => void }

const MAX_MB = 16;

export function PublicacionDialog({ abierto, publicacion, fechaInicial, puedeGestionar, onClose }: Props) {
  const canales = useCanalesSociales();
  const guardar = useGuardarPublicacion();
  const accion = useAccionPublicacion();
  const eliminar = useEliminarPublicacion();
  const [canal, setCanal] = useState("");
  const [texto, setTexto] = useState("");
  const [fecha, setFecha] = useState("");
  const [archivo, setArchivo] = useState<File | null>(null);
  const [errores, setErrores] = useState<Record<string, string>>({});
  const editable = !publicacion || EDITABLE.includes(publicacion.estado ?? "borrador");
  const lectura = !puedeGestionar || !editable;

  useEffect(() => {
    if (!abierto) return;
    setCanal(publicacion ? String(publicacion.canal) : "");
    setTexto(publicacion?.texto ?? "");
    setFecha(publicacion?.programada_en ? formatDateTime(publicacion.programada_en) : fechaInicial ? formatDateTime(fechaInicial) : "");
    setArchivo(null);
    setErrores({});
  }, [abierto, publicacion, fechaInicial]);

  const validar = () => {
    const e: Record<string, string> = {};
    if (!canal) e.canal = "Elige un canal.";
    const cuando = fecha.trim() ? parseDateTime(fecha) : null;
    if (fecha.trim() && !cuando) e.programada_en = "Usa el formato dd/mm/aaaa HH:mm.";
    if (archivo && archivo.size > MAX_MB * 1024 * 1024) e.adjunto = `El archivo no puede superar ${MAX_MB} MB.`;
    setErrores(e);
    return { ok: !Object.keys(e).length, cuando };
  };

  const enviar = () => {
    const { ok, cuando } = validar();
    if (!ok) return;
    const fd = new FormData();
    fd.append("canal", canal);
    fd.append("texto", texto);
    if (cuando) fd.append("programada_en", cuando.toISOString());
    else if (publicacion) fd.append("programada_en", "");
    if (archivo) fd.append("adjunto", archivo);
    guardar.mutate({ id: publicacion?.id, datos: fd }, {
      onSuccess: onClose,
      onError: (err) => {
        const p = parseApiError(err);
        setErrores(Object.fromEntries(Object.entries(p.fieldErrors).map(([k, m]) => [k, m[0]])));
      },
    });
  };

  const e = publicacion ? ESTADO_PUBLICACION[publicacion.estado ?? "borrador"] : null;
  const accionar = (a: "cancelar" | "publicar-ahora") => publicacion && accion.mutate({ id: publicacion.id, accion: a }, { onSuccess: onClose, onError: (x) => notifyError(x) });

  return (
    <Dialog open={abierto} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        {publicacion ? "Publicación" : "Nueva publicación"}
        {e && <Chip size="small" label={e.label} color={e.color} />}
      </DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          {publicacion?.estado === "fallida" && <Alert severity="error">{publicacion.ultimo_error || "Falló la publicación."} Intentos: {publicacion.intentos}/{publicacion.max_intentos}. Al guardar se reprograma.</Alert>}
          {publicacion?.estado === "publicada" && <Typography variant="body2" color="text.secondary">Publicada el {formatDateTime(publicacion.publicada_en)} · ID {publicacion.external_post_id}</Typography>}
          <TextField select label="Canal" value={canal} onChange={(ev) => setCanal(ev.target.value)} disabled={lectura} error={!!errores.canal} helperText={errores.canal}>
            {(canales.data ?? []).map((c) => <MenuItem key={c.id} value={String(c.id)}>{c.nombre}</MenuItem>)}
          </TextField>
          <TextField label="Texto" multiline minRows={4} value={texto} onChange={(ev) => setTexto(ev.target.value)} disabled={lectura} error={!!errores.texto} helperText={errores.texto} />
          <TextField label="Fecha y hora (dd/mm/aaaa HH:mm)" placeholder="31/12/2026 09:30" value={fecha} onChange={(ev) => setFecha(ev.target.value)} disabled={lectura}
            error={!!errores.programada_en} helperText={errores.programada_en ?? "Vacío = borrador."} />
          <div>
            <Button component="label" variant="outlined" disabled={lectura}>
              {archivo ? archivo.name : "Adjuntar imagen o video"}
              <input hidden type="file" accept="image/png,image/jpeg,image/webp,video/mp4,video/webm" onChange={(ev) => setArchivo(ev.target.files?.[0] ?? null)} />
            </Button>
            {publicacion?.adjunto && !archivo && <Typography variant="caption" sx={{ ml: 1 }} color="text.secondary">Ya tiene un adjunto ({publicacion.adjunto_tipo}).</Typography>}
            {errores.adjunto && <Typography variant="caption" color="error" sx={{ display: "block" }}>{errores.adjunto}</Typography>}
          </div>
        </Stack>
      </DialogContent>
      <DialogActions sx={{ justifyContent: "space-between" }}>
        <Stack direction="row" spacing={1}>
          {publicacion && puedeGestionar && editable && <>
            <Button color="warning" disabled={accion.isPending} onClick={() => accionar("publicar-ahora")}>Publicar ahora</Button>
            <Button color="inherit" disabled={accion.isPending} onClick={() => accionar("cancelar")}>Cancelar publicación</Button>
          </>}
          {publicacion && puedeGestionar && publicacion.estado !== "publicando" && (
            <Button color="error" disabled={eliminar.isPending}
              onClick={() => { if (window.confirm("¿Eliminar esta publicación del calendario?")) eliminar.mutate(publicacion.id, { onSuccess: onClose }); }}>Eliminar</Button>
          )}
        </Stack>
        <Stack direction="row" spacing={1}>
          <Button onClick={onClose}>Cerrar</Button>
          {!lectura && <Button variant="contained" disabled={guardar.isPending} onClick={enviar}>Guardar</Button>}
        </Stack>
      </DialogActions>
    </Dialog>
  );
}
