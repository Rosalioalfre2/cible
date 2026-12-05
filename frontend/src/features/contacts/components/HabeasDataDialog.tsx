"use client";

import { useEffect } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  TextField,
} from "@mui/material";
import { notifyError, notifySuccess } from "@/utils/notify";
import { updateHabeasData } from "../api";
import { HABEAS_CANALES, HABEAS_DATA_META } from "../constants";
import type { HabeasDataEstado } from "../types";

const habeasSchema = z.object({
  estado: z.enum(["pendiente", "opt_in", "opt_out"]),
  canal: z.string().trim().min(1, "Selecciona el canal."),
  fuente: z.string(),
  evidencia: z.string(),
});

type HabeasFormValues = z.infer<typeof habeasSchema>;

interface HabeasDataDialogProps {
  open: boolean;
  onClose: () => void;
  contactId: number;
  contactName: string;
  currentEstado?: HabeasDataEstado;
}

export function HabeasDataDialog({
  open,
  onClose,
  contactId,
  contactName,
  currentEstado = "pendiente",
}: HabeasDataDialogProps) {
  const queryClient = useQueryClient();

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<HabeasFormValues>({
    resolver: zodResolver(habeasSchema),
    defaultValues: {
      estado: currentEstado,
      canal: "manual",
      fuente: "",
      evidencia: "",
    },
  });

  useEffect(() => {
    if (!open) return;
    reset({
      estado: currentEstado,
      canal: "manual",
      fuente: "",
      evidencia: "",
    });
  }, [open, currentEstado, reset]);

  const mutation = useMutation({
    mutationFn: (values: HabeasFormValues) => updateHabeasData(contactId, values),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess("Consentimiento Habeas Data registrado en bitácora.");
      onClose();
    },
    onError: (err) => notifyError(err, "No se pudo actualizar Habeas Data."),
  });

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle sx={{ fontWeight: 750 }}>Registrar Consentimiento Habeas Data</DialogTitle>
      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Alert severity="info">
            Contacto: <strong>{contactName}</strong>. Cada cambio genera un registro inmutable con
            usuario, fecha e IP.
          </Alert>

          <Controller
            name="estado"
            control={control}
            render={({ field }) => (
              <FormControl fullWidth size="small">
                <InputLabel>Nuevo estado</InputLabel>
                <Select label="Nuevo estado" {...field}>
                  {Object.entries(HABEAS_DATA_META).map(([key, meta]) => (
                    <MenuItem key={key} value={key}>
                      {meta.label} — {meta.description}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            )}
          />

          <Controller
            name="canal"
            control={control}
            render={({ field }) => (
              <FormControl fullWidth size="small" error={Boolean(errors.canal)}>
                <InputLabel>Canal</InputLabel>
                <Select label="Canal" {...field}>
                  {HABEAS_CANALES.map((c) => (
                    <MenuItem key={c.value} value={c.value}>
                      {c.label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            )}
          />

          <Controller
            name="fuente"
            control={control}
            render={({ field }) => (
              <TextField
                {...field}
                label="Fuente / Formulario"
                placeholder="Ej. Mensaje bienvenida WhatsApp, Formulario Web"
                size="small"
                fullWidth
              />
            )}
          />

          <Controller
            name="evidencia"
            control={control}
            render={({ field }) => (
              <TextField
                {...field}
                label="Evidencia / Observación"
                multiline
                minRows={3}
                placeholder="Detalle del consentimiento o solicitud de baja..."
                fullWidth
              />
            )}
          />
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button type="submit" variant="contained" disabled={mutation.isPending}>
            {mutation.isPending ? "Registrando..." : "Guardar registro"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
