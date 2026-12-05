"use client";

import { useEffect } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import {
  Box,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormHelperText,
  Grid,
  InputLabel,
  MenuItem,
  Select,
  TextField,
} from "@mui/material";
import { MessageSquarePlus } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import { createConversation } from "../api";
import { newConversationSchema, type NewConversationFormValues } from "../schemas";
import {
  PRIORIDAD_META,
  type ChannelItem,
  type Conversation,
  type ConversationPrioridad,
  type DepartmentItem,
} from "../types";

interface NewConversationDialogProps {
  open: boolean;
  channels: ChannelItem[];
  departments: DepartmentItem[];
  onClose: () => void;
  onCreated: (conv: Conversation) => void;
}

export function NewConversationDialog({
  open,
  channels,
  departments,
  onClose,
  onCreated,
}: NewConversationDialogProps) {
  const activeChannels = channels.filter((c) => c.activo !== false);

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<NewConversationFormValues>({
    resolver: zodResolver(newConversationSchema),
    defaultValues: {
      canal: activeChannels[0]?.id ?? 0,
      contacto_external_id: "",
      contacto_nombre: "",
      contacto_telefono: "",
      asunto: "",
      departamento: null,
      prioridad: "normal",
    },
  });

  useEffect(() => {
    if (open) {
      reset({
        canal: activeChannels[0]?.id ?? 0,
        contacto_external_id: "",
        contacto_nombre: "",
        contacto_telefono: "",
        asunto: "",
        departamento: null,
        prioridad: "normal",
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, reset]);

  const mutation = useMutation({
    mutationFn: (values: NewConversationFormValues) =>
      createConversation({
        canal: values.canal,
        contacto_external_id: values.contacto_external_id,
        contacto_nombre: values.contacto_nombre || "",
        contacto_telefono: values.contacto_telefono || "",
        asunto: values.asunto || "",
        departamento: values.departamento,
        prioridad: values.prioridad,
      }),
    onSuccess: (conv) => {
      notifySuccess("Conversación creada correctamente.");
      onCreated(conv);
      onClose();
    },
    onError: (err) => notifyError(err, "No se pudo crear la conversación."),
  });

  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <MessageSquarePlus size={20} />
        <span>Nueva conversación</span>
      </DialogTitle>

      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))} noValidate>
        <DialogContent dividers>
          <Grid container spacing={2}>
            <Grid size={{ xs: 12 }}>
              <Controller
                name="canal"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth required error={Boolean(errors.canal)}>
                    <InputLabel>Canal</InputLabel>
                    <Select
                      label="Canal"
                      value={field.value || ""}
                      onChange={(e) => field.onChange(Number(e.target.value))}
                    >
                      {activeChannels.map((ch) => (
                        <MenuItem key={ch.id} value={ch.id}>
                          {ch.nombre} ({ch.tipo})
                        </MenuItem>
                      ))}
                    </Select>
                    {errors.canal && <FormHelperText>{errors.canal.message}</FormHelperText>}
                  </FormControl>
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="contacto_external_id"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="ID Externo / WhatsApp / Sesión"
                    placeholder="Ej. 50370001234"
                    fullWidth
                    required
                    error={Boolean(errors.contacto_external_id)}
                    helperText={errors.contacto_external_id?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="contacto_nombre"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Nombre del contacto"
                    placeholder="Ej. María González"
                    fullWidth
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="contacto_telefono"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Teléfono"
                    placeholder="+503 7000-1234"
                    fullWidth
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="prioridad"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth>
                    <InputLabel>Prioridad</InputLabel>
                    <Select {...field} label="Prioridad">
                      {(Object.keys(PRIORIDAD_META) as ConversationPrioridad[]).map((p) => (
                        <MenuItem key={p} value={p}>
                          {PRIORIDAD_META[p].label}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="departamento"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth>
                    <InputLabel>Área / Departamento</InputLabel>
                    <Select
                      label="Área / Departamento"
                      value={field.value ?? ""}
                      onChange={(e) => {
                        const val = String(e.target.value);
                        field.onChange(val === "" ? null : Number(val));
                      }}
                    >
                      <MenuItem value="">Automático del canal</MenuItem>
                      {departments.map((d) => (
                        <MenuItem key={d.id} value={d.id}>
                          {d.nombre}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="asunto"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Asunto (opcional)"
                    placeholder="Consulta de programa"
                    fullWidth
                  />
                )}
              />
            </Grid>
          </Grid>
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 1.5 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button
            type="submit"
            variant="contained"
            disabled={mutation.isPending || activeChannels.length === 0}
            startIcon={mutation.isPending ? <CircularProgress size={15} color="inherit" /> : <MessageSquarePlus size={15} />}
          >
            Crear conversación
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
