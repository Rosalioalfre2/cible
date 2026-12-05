"use client";

import { useEffect } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Autocomplete,
  Box,
  Button,
  Checkbox,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormControlLabel,
  FormHelperText,
  InputLabel,
  MenuItem,
  Select,
  TextField,
} from "@mui/material";
import type { UserOption } from "@/features/contacts/types";
import { notifyError, notifySuccess } from "@/utils/notify";
import { deriveCase } from "../api";
import type { Case, DepartmentOption } from "../types";

const deriveSchema = z.object({
  departamento_destino: z.number().min(1, "Selecciona el área destino."),
  usuario_destino: z.number().nullable(),
  motivo: z.string().trim().min(3, "Describe el motivo (mínimo 3 caracteres)."),
  mantener_asignado: z.boolean(),
});

type DeriveFormValues = z.infer<typeof deriveSchema>;

interface DeriveCaseDialogProps {
  open: boolean;
  onClose: () => void;
  caseItem: Case;
  departments: DepartmentOption[];
  users: UserOption[];
}

export function DeriveCaseDialog({
  open,
  onClose,
  caseItem,
  departments,
  users,
}: DeriveCaseDialogProps) {
  const queryClient = useQueryClient();

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<DeriveFormValues>({
    resolver: zodResolver(deriveSchema),
    defaultValues: {
      departamento_destino: 0,
      usuario_destino: null,
      motivo: "",
      mantener_asignado: false,
    },
  });

  useEffect(() => {
    if (!open) return;
    reset({
      departamento_destino: 0,
      usuario_destino: null,
      motivo: "",
      mantener_asignado: false,
    });
  }, [open, reset]);

  const mutation = useMutation({
    mutationFn: (v: DeriveFormValues) => deriveCase(caseItem.id, v),
    onSuccess: (deriv) => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess(`Caso derivado a ${deriv.departamento_destino_nombre}.`);
      onClose();
    },
    onError: (err) => notifyError(err, "No se pudo derivar el caso."),
  });

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle sx={{ fontWeight: 750 }}>
        Derivar Caso {caseItem.codigo} entre Áreas
      </DialogTitle>
      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Alert severity="info">
            Área actual: <strong>{caseItem.departamento_nombre || "Sin área asignada"}</strong>. La
            derivación queda registrada en el Chatter y en la bitácora de seguridad.
          </Alert>

          <Controller
            name="departamento_destino"
            control={control}
            render={({ field }) => (
              <FormControl fullWidth size="small" error={Boolean(errors.departamento_destino)}>
                <InputLabel>Área / Departamento destino *</InputLabel>
                <Select
                  label="Área / Departamento destino *"
                  value={field.value || ""}
                  onChange={(e) => field.onChange(Number(e.target.value))}
                >
                  {departments.map((d) => (
                    <MenuItem key={d.id} value={d.id}>
                      {d.nombre}
                    </MenuItem>
                  ))}
                </Select>
                {errors.departamento_destino && (
                  <FormHelperText>{errors.departamento_destino.message}</FormHelperText>
                )}
              </FormControl>
            )}
          />

          <Controller
            name="usuario_destino"
            control={control}
            render={({ field }) => (
              <Autocomplete
                size="small"
                options={users}
                getOptionLabel={(u) => u.nombre_completo || u.email}
                value={users.find((u) => u.id === field.value) ?? null}
                onChange={(_, val) => field.onChange(val ? val.id : null)}
                renderInput={(params) => (
                  <TextField {...params} label="Responsable destino (opcional)" />
                )}
              />
            )}
          />

          <Controller
            name="motivo"
            control={control}
            render={({ field }) => (
              <TextField
                {...field}
                label="Motivo de derivación *"
                multiline
                minRows={3}
                fullWidth
                error={Boolean(errors.motivo)}
                helperText={errors.motivo?.message}
              />
            )}
          />

          <Controller
            name="mantener_asignado"
            control={control}
            render={({ field }) => (
              <FormControlLabel
                control={
                  <Checkbox
                    checked={field.value}
                    onChange={(e) => field.onChange(e.target.checked)}
                  />
                }
                label="Mantener responsable actual si no se elige un nuevo usuario"
              />
            )}
          />
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button type="submit" variant="contained" disabled={mutation.isPending}>
            {mutation.isPending ? "Derivando..." : "Confirmar derivación"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
