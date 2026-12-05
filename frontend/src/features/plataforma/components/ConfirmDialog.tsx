"use client";

import { Button, Dialog, DialogActions, DialogContent, DialogContentText, DialogTitle } from "@mui/material";

interface ConfirmDialogProps {
  open: boolean;
  titulo: string;
  mensaje: string;
  textoConfirmar: string;
  color?: "primary" | "error" | "warning";
  cargando?: boolean;
  onCancelar: () => void;
  onConfirmar: () => void;
}

export function ConfirmDialog({
  open,
  titulo,
  mensaje,
  textoConfirmar,
  color = "primary",
  cargando = false,
  onCancelar,
  onConfirmar,
}: ConfirmDialogProps) {
  return (
    <Dialog open={open} onClose={onCancelar} maxWidth="xs" fullWidth>
      <DialogTitle>{titulo}</DialogTitle>
      <DialogContent>
        <DialogContentText>{mensaje}</DialogContentText>
      </DialogContent>
      <DialogActions>
        <Button onClick={onCancelar} disabled={cargando}>
          Cancelar
        </Button>
        <Button variant="contained" color={color} onClick={onConfirmar} disabled={cargando}>
          {cargando ? "Procesando..." : textoConfirmar}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
