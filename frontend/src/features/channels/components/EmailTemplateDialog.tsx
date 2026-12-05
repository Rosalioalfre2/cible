"use client";

import { useEffect } from "react";
import { Controller, useForm } from "react-hook-form";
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
  FormControl,
  FormControlLabel,
  Grid,
  InputLabel,
  MenuItem,
  Select,
  Switch,
  TextField,
  Typography,
} from "@mui/material";
import { FileText, Save } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import { createEmailTemplate, updateEmailTemplate } from "../api";
import { emailTemplateFormSchema, type EmailTemplateFormValues } from "../schemas";
import type { Department, EmailTemplate } from "../types";

interface EmailTemplateDialogProps {
  open: boolean;
  template: EmailTemplate | null;
  departments: Department[];
  onClose: () => void;
  onSaved: () => void;
}

const VARIABLE_CHIPS = ["{{nombre}}", "{{correo}}", "{{organizacion}}", "{{asesor}}", "{{asunto}}"];

export function EmailTemplateDialog({
  open,
  template,
  departments,
  onClose,
  onSaved,
}: EmailTemplateDialogProps) {
  const isEdit = Boolean(template);

  const {
    control,
    handleSubmit,
    reset,
    getValues,
    setValue,
    formState: { errors },
  } = useForm<EmailTemplateFormValues>({
    resolver: zodResolver(emailTemplateFormSchema),
    defaultValues: {
      nombre: "",
      asunto: "",
      cuerpo_texto: "",
      cuerpo_html: "",
      firma_area: "",
      departamento: null,
      activo: true,
    },
  });

  useEffect(() => {
    if (!open) return;
    if (template) {
      reset({
        nombre: template.nombre,
        asunto: template.asunto,
        cuerpo_texto: template.cuerpo_texto ?? "",
        cuerpo_html: template.cuerpo_html ?? "",
        firma_area: template.firma_area ?? "",
        departamento: template.departamento ?? null,
        activo: template.activo ?? true,
      });
    } else {
      reset({
        nombre: "",
        asunto: "",
        cuerpo_texto: "",
        cuerpo_html: "",
        firma_area: "",
        departamento: null,
        activo: true,
      });
    }
  }, [open, template, reset]);

  const mutation = useMutation({
    mutationFn: async (values: EmailTemplateFormValues) => {
      const payload = {
        nombre: values.nombre,
        asunto: values.asunto,
        cuerpo_texto: values.cuerpo_texto,
        cuerpo_html: values.cuerpo_html || "",
        firma_area: values.firma_area || "",
        departamento: values.departamento,
        activo: values.activo,
      };
      if (template) {
        return updateEmailTemplate(template.id, payload);
      }
      return createEmailTemplate(payload);
    },
    onSuccess: () => {
      notifySuccess(isEdit ? "Plantilla de correo actualizada." : "Plantilla de correo creada.");
      onSaved();
      onClose();
    },
    onError: (err) => notifyError(err, "No se pudo guardar la plantilla de correo."),
  });

  const insertVariable = (token: string) => {
    const current = getValues("cuerpo_texto") || "";
    setValue("cuerpo_texto", `${current}${current && !current.endsWith(" ") ? " " : ""}${token}`, {
      shouldDirty: true,
    });
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <FileText size={20} />
        <Typography variant="h6" component="span" sx={{ fontWeight: 750 }}>
          {isEdit ? `Editar plantilla: ${template?.nombre}` : "Nueva plantilla de correo"}
        </Typography>
      </DialogTitle>

      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))} noValidate>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Grid container spacing={2}>
            <Grid size={{ xs: 12, md: 6 }}>
              <Controller
                name="nombre"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Nombre de la plantilla"
                    placeholder="Ej. Agradecimiento a donante"
                    fullWidth
                    required
                    error={Boolean(errors.nombre)}
                    helperText={errors.nombre?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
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
                        const raw = String(e.target.value);
                        field.onChange(raw === "" ? null : Number(raw));
                      }}
                    >
                      <MenuItem value="">General (todas las áreas)</MenuItem>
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

            <Grid size={{ xs: 12 }}>
              <Controller
                name="asunto"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Asunto del correo"
                    placeholder="Ej. Gracias por tu apoyo, {{nombre}}"
                    fullWidth
                    required
                    error={Boolean(errors.asunto)}
                    helperText={errors.asunto?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12 }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap", mb: 1 }}>
                <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600 }}>
                  Variables rápidas:
                </Typography>
                {VARIABLE_CHIPS.map((tok) => (
                  <Chip
                    key={tok}
                    label={tok}
                    size="small"
                    variant="outlined"
                    onClick={() => insertVariable(tok)}
                    sx={{ fontFamily: "monospace", fontSize: 11.5 }}
                  />
                ))}
              </Box>
              <Controller
                name="cuerpo_texto"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Cuerpo del mensaje"
                    multiline
                    rows={6}
                    fullWidth
                    required
                    error={Boolean(errors.cuerpo_texto)}
                    helperText={errors.cuerpo_texto?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12 }}>
              <Controller
                name="firma_area"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Firma del área"
                    multiline
                    rows={3}
                    fullWidth
                    placeholder="Coordinación de Alianzas — {{organizacion}}"
                    helperText="Se agrega automáticamente al renderizar esta plantilla en la bandeja."
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12 }}>
              <Controller
                name="activo"
                control={control}
                render={({ field }) => (
                  <FormControlLabel
                    control={<Switch checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />}
                    label={field.value ? "Plantilla activa" : "Plantilla inactiva"}
                  />
                )}
              />
            </Grid>
          </Grid>
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 1.75 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button
            type="submit"
            variant="contained"
            disabled={mutation.isPending}
            startIcon={mutation.isPending ? <CircularProgress size={16} color="inherit" /> : <Save size={16} />}
          >
            {isEdit ? "Guardar cambios" : "Crear plantilla"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
