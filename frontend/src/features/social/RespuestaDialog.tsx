"use client";

import { useState } from "react";
import { Button, Dialog, DialogActions, DialogContent, DialogTitle, TextField, Typography } from "@mui/material";
import { type Comentario, useResponder } from "./api";

export function RespuestaDialog({ comentario, onClose }: { comentario: Comentario | null; onClose: () => void }) {
  const [texto, setTexto] = useState("");
  const responder = useResponder();
  const cerrar = () => { setTexto(""); onClose(); };
  return (
    <Dialog open={!!comentario} onClose={cerrar} fullWidth maxWidth="sm">
      <DialogTitle>Responder comentario</DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>{comentario?.autor_nombre}: {comentario?.texto}</Typography>
        <TextField autoFocus fullWidth multiline minRows={3} label="Respuesta" value={texto} onChange={(e) => setTexto(e.target.value)} slotProps={{ htmlInput: { maxLength: 2000 } }} />
      </DialogContent>
      <DialogActions>
        <Button onClick={cerrar}>Cancelar</Button>
        <Button variant="contained" disabled={!texto.trim() || responder.isPending}
          onClick={() => comentario && responder.mutate({ id: comentario.id, texto: texto.trim() }, { onSuccess: cerrar })}>Enviar</Button>
      </DialogActions>
    </Dialog>
  );
}
