"use client";

import { useEffect } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Box,
  Button,
  Checkbox,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  Grid,
  TextField,
} from "@mui/material";
import { notifyError, notifySuccess } from "@/utils/notify";
import { createAlliedOrg, updateAlliedOrg } from "../api";
import { displayDateToIso, isoToDisplayDate } from "../dateUtils";
import type {
  AlliedOrganization,
  AlliedOrganizationRequest,
  CustomFieldDefinition,
} from "../types";
import { DynamicFieldsRenderer } from "./DynamicFieldsRenderer";

const alliedOrgSchema = z.object({
  nombre: z.string().trim().min(1, "El nombre es obligatorio."),
  siglas: z.string(),
  tipo: z.string(),
  sector: z.string(),
  sitio_web: z
    .string()
    .trim()
    .refine((v) => v === "" || /^https?:\/\/.+/.test(v), "Ingresa una URL válida (http/https)."),
  correo: z
    .string()
    .trim()
    .refine((v) => v === "" || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v), "Correo inválido."),
  telefono: z.string(),
  direccion: z.string(),
  ciudad: z.string(),
  pais: z.string(),
  notas: z.string(),
  activo: z.boolean(),
  campos_dinamicos: z.record(z.string(), z.unknown()),
});

type AlliedOrgFormValues = z.infer<typeof alliedOrgSchema>;

interface AlliedOrgFormDialogProps {
  open: boolean;
  onClose: () => void;
  org?: AlliedOrganization | null;
  customFields: CustomFieldDefinition[];
}

export function AlliedOrgFormDialog({
  open,
  onClose,
  org,
  customFields,
}: AlliedOrgFormDialogProps) {
  const queryClient = useQueryClient();
  const isEditing = Boolean(org);

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<AlliedOrgFormValues>({
    resolver: zodResolver(alliedOrgSchema),
    defaultValues: {
      nombre: "",
      siglas: "",
      tipo: "aliada",
      sector: "",
      sitio_web: "",
      correo: "",
      telefono: "",
      direccion: "",
      ciudad: "",
      pais: "",
      notas: "",
      activo: true,
      campos_dinamicos: {},
    },
  });

  useEffect(() => {
    if (!open) return;
    const existingDyn =
      org?.campos_dinamicos && typeof org.campos_dinamicos === "object"
        ? (org.campos_dinamicos as Record<string, unknown>)
        : {};
    const initialDyn: Record<string, unknown> = {};
    for (const def of customFields) {
      if (def.activo === false) continue;
      const raw = existingDyn[def.clave];
      if (def.tipo === "booleano") {
        initialDyn[def.clave] = Boolean(raw);
      } else if (def.tipo === "fecha") {
        initialDyn[def.clave] = typeof raw === "string" ? isoToDisplayDate(raw) : "";
      } else {
        initialDyn[def.clave] = raw ?? "";
      }
    }

    reset({
      nombre: org?.nombre ?? "",
      siglas: org?.siglas ?? "",
      tipo: org?.tipo || "aliada",
      sector: org?.sector ?? "",
      sitio_web: org?.sitio_web ?? "",
      correo: org?.correo ?? "",
      telefono: org?.telefono ?? "",
      direccion: org?.direccion ?? "",
      ciudad: org?.ciudad ?? "",
      pais: org?.pais ?? "",
      notas: org?.notas ?? "",
      activo: org?.activo ?? true,
      campos_dinamicos: initialDyn,
    });
  }, [open, org, customFields, reset]);

  const mutation = useMutation({
    mutationFn: async (values: AlliedOrgFormValues) => {
      const cleanedDyn: Record<string, unknown> = {};
      for (const def of customFields) {
        if (def.activo === false) continue;
        const val = values.campos_dinamicos[def.clave];
        if (def.tipo === "booleano") {
          cleanedDyn[def.clave] = Boolean(val);
        } else if (def.tipo === "fecha") {
          const strVal = typeof val === "string" ? val.trim() : "";
          if (strVal) {
            const iso = displayDateToIso(strVal);
            if (!iso) {
              throw { detail: `Fecha inválida en "${def.etiqueta}". Usa dd/mm/yyyy.` };
            }
            cleanedDyn[def.clave] = iso;
          }
        } else if (def.tipo === "numero") {
          if (val !== "" && val !== null && val !== undefined) {
            cleanedDyn[def.clave] = Number(val);
          }
        } else if (val !== "" && val !== null && val !== undefined) {
          cleanedDyn[def.clave] = val;
        }
      }

      const payload: AlliedOrganizationRequest = {
        ...values,
        campos_dinamicos: cleanedDyn,
      };
      if (org) {
        return updateAlliedOrg(org.id, payload);
      }
      return createAlliedOrg(payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts", "allied-orgs"] });
      notifySuccess(isEditing ? "Organización aliada actualizada." : "Organización aliada creada.");
      onClose();
    },
    onError: (err) => notifyError(err, "No se pudo guardar la organización aliada."),
  });

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle sx={{ fontWeight: 750 }}>
        {isEditing ? `Editar organización: ${org?.nombre}` : "Nueva Organización Aliada"}
      </DialogTitle>
      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Grid container spacing={2}>
            <Grid size={{ xs: 12, sm: 8 }}>
              <Controller
                name="nombre"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Nombre de la organización *"
                    size="small"
                    fullWidth
                    error={Boolean(errors.nombre)}
                    helperText={errors.nombre?.message}
                  />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="siglas"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="Siglas" size="small" fullWidth />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="tipo"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Tipo"
                    placeholder="Ej. aliada, educativa, comunitaria"
                    size="small"
                    fullWidth
                  />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="sector"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Sector"
                    placeholder="Ej. Educación, Salud, Derechos Humanos"
                    size="small"
                    fullWidth
                  />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="correo"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Correo"
                    size="small"
                    fullWidth
                    error={Boolean(errors.correo)}
                    helperText={errors.correo?.message}
                  />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="telefono"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="Teléfono" size="small" fullWidth />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="sitio_web"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Sitio web"
                    placeholder="https://..."
                    size="small"
                    fullWidth
                    error={Boolean(errors.sitio_web)}
                    helperText={errors.sitio_web?.message}
                  />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="direccion"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="Dirección" size="small" fullWidth />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="ciudad"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="Ciudad" size="small" fullWidth />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="pais"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="País" size="small" fullWidth />
                )}
              />
            </Grid>
          </Grid>

          <DynamicFieldsRenderer definitions={customFields} control={control} />

          <Controller
            name="notas"
            control={control}
            render={({ field }) => (
              <TextField {...field} label="Notas" multiline minRows={2} fullWidth />
            )}
          />

          <Controller
            name="activo"
            control={control}
            render={({ field }) => (
              <FormControlLabel
                control={<Checkbox checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />}
                label="Organización activa"
              />
            )}
          />
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button type="submit" variant="contained" disabled={mutation.isPending}>
            {mutation.isPending ? "Guardando..." : isEditing ? "Guardar cambios" : "Crear organización"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
