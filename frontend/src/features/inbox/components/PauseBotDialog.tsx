"use client";

import { useEffect } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import {
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  Radio,
  RadioGroup,
  TextField,
  Typography,
} from "@mui/material";
import { BotOff } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import { pauseConversationBot } from "../api";
import { pauseBotSchema, type PauseBotFormValues } from "../schemas";
import type { Conversation } from "../types";

interface PauseBotDialogProps {
  open: boolean;
  conversation: Conversation | null;
  onClose: () => void;
  onPaused: (updated: Conversation) => void;
}

const PRESET_MINUTES = [
  { label: "15 min", value: 15 },
  { label: "30 min", value: 30 },
  { label: "1 hora", value: 60 },
  { label: "4 horas", value: 240 },
  { label: "24 horas", value: 1440 },
];

export function PauseBotDialog({ open, conversation, onClose, onPaused }: PauseBotDialogProps) {
  const {
    control,
    handleSubmit,
    reset,
    setValue,
    formState: { errors },
  } = useForm<PauseBotFormValues>({
    resolver: zodResolver(pauseBotSchema),
    defaultValues: {
      modo: "temporal",
      minutos: 60,
      motivo: "",
    },
  });

  useEffect(() => {
    if (open) {
      reset({ modo: "temporal", minutos: 60, motivo: "" });
    }
  }, [open, reset]);

  const modo = useWatch({ control, name: "modo" });
  const currentMinutos = useWatch({ control, name: "minutos" });

  const mutation = useMutation({
    mutationFn: async (values: PauseBotFormValues) => {
      if (!conversation) throw new Error("No hay conversación seleccionada.");
      return pauseConversationBot(conversation.id, {
        minutos: values.modo === "temporal" ? values.minutos ?? 60 : null,
        motivo: values.motivo || "",
      });
    },
    onSuccess: (updated) => {
      notifySuccess("Bot pausado en esta conversación.");
      onPaused(updated);
      onClose();
    },
    onError: (err) => notifyError(err, "No se pudo pausar el bot."),
  });

  return (
    <Dialog open={open} onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <BotOff size={20} />
        <span>Pausar respuestas automáticas</span>
      </DialogTitle>

      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))} noValidate>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Typography variant="body2" color="text.secondary">
            Mientras el bot esté pausado, esta conversación no disparará respuestas automáticas ni flujos de bienvenida.
          </Typography>

          <Controller
            name="modo"
            control={control}
            render={({ field }) => (
              <RadioGroup {...field} row>
                <FormControlLabel value="temporal" control={<Radio size="small" />} label="Temporal" />
                <FormControlLabel value="indefinido" control={<Radio size="small" />} label="Hasta reanudar manualmente" />
              </RadioGroup>
            )}
          />

          {modo === "temporal" && (
            <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
              <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
                {PRESET_MINUTES.map((preset) => (
                  <Chip
                    key={preset.value}
                    size="small"
                    label={preset.label}
                    color={currentMinutos === preset.value ? "primary" : "default"}
                    variant={currentMinutos === preset.value ? "filled" : "outlined"}
                    onClick={() => setValue("minutos", preset.value)}
                  />
                ))}
              </Box>
              <Controller
                name="minutos"
                control={control}
                render={({ field }) => (
                  <TextField
                    label="Duración en minutos"
                    type="number"
                    size="small"
                    fullWidth
                    value={field.value ?? ""}
                    onChange={(e) => {
                      const num = e.target.value === "" ? null : Number(e.target.value);
                      field.onChange(Number.isNaN(num) ? null : num);
                    }}
                    error={Boolean(errors.minutos)}
                    helperText={errors.minutos?.message}
                  />
                )}
              />
            </Box>
          )}

          <Controller
            name="motivo"
            control={control}
            render={({ field }) => (
              <TextField
                {...field}
                label="Motivo (opcional)"
                size="small"
                fullWidth
                placeholder="Ej. Atención personalizada por asesor"
                error={Boolean(errors.motivo)}
                helperText={errors.motivo?.message}
              />
            )}
          />
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 1.5 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button
            type="submit"
            variant="contained"
            color="warning"
            disabled={mutation.isPending}
            startIcon={mutation.isPending ? <CircularProgress size={15} color="inherit" /> : <BotOff size={15} />}
          >
            Pausar bot
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
