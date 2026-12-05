"use client";

import { useEffect } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Autocomplete,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  Grid,
  InputLabel,
  MenuItem,
  Select,
  TextField,
  Typography,
} from "@mui/material";
import { notifyError, notifySuccess } from "@/utils/notify";
import { createContact, updateContact } from "../api";
import { HABEAS_CANALES, HABEAS_DATA_META } from "../constants";
import { displayDateToIso, isoToDisplayDate } from "../dateUtils";
import type {
  AlliedOrganization,
  Contact,
  ContactRequest,
  ContactTag,
  CustomFieldDefinition,
  HabeasDataEstado,
  UserOption,
} from "../types";
import { DynamicFieldsRenderer } from "./DynamicFieldsRenderer";

const contactSchema = z.object({
  nombre: z.string().trim().min(1, "El nombre es obligatorio."),
  apellido: z.string(),
  correo: z
    .string()
    .trim()
    .refine((v) => v === "" || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v), "Correo inválido."),
  telefono: z.string(),
  whatsapp_id: z.string(),
  instagram_handle: z.string(),
  facebook_psid: z.string(),
  organizacion_aliada: z.number().nullable(),
  cargo: z.string(),
  ciudad: z.string(),
  pais: z.string(),
  canal_origen: z.string(),
  propietario: z.number().nullable(),
  etiquetas_ids: z.array(z.number()),
  habeas_data_estado: z.enum(["pendiente", "opt_in", "opt_out"]),
  habeas_data_canal: z.string(),
  habeas_data_nota: z.string(),
  notas: z.string(),
  campos_dinamicos: z.record(z.string(), z.unknown()),
});

type ContactFormValues = z.infer<typeof contactSchema>;

interface ContactFormDialogProps {
  open: boolean;
  onClose: () => void;
  contact?: Contact | null;
  tags: ContactTag[];
  alliedOrgs: AlliedOrganization[];
  users: UserOption[];
  customFields: CustomFieldDefinition[];
  onSaved?: (saved: Contact) => void;
}

function buildInitialDynamicValues(
  customFields: CustomFieldDefinition[],
  existing: Record<string, unknown> | undefined,
): Record<string, unknown> {
  const result: Record<string, unknown> = {};
  for (const def of customFields) {
    if (def.activo === false) continue;
    const raw = existing?.[def.clave];
    if (def.tipo === "booleano") {
      result[def.clave] = Boolean(raw);
    } else if (def.tipo === "fecha") {
      result[def.clave] = typeof raw === "string" ? isoToDisplayDate(raw) : "";
    } else {
      result[def.clave] = raw ?? "";
    }
  }
  return result;
}

export function ContactFormDialog({
  open,
  onClose,
  contact,
  tags,
  alliedOrgs,
  users,
  customFields,
  onSaved,
}: ContactFormDialogProps) {
  const queryClient = useQueryClient();
  const isEditing = Boolean(contact);

  const {
    control,
    handleSubmit,
    reset,
    setError,
    formState: { errors },
  } = useForm<ContactFormValues>({
    resolver: zodResolver(contactSchema),
    defaultValues: {
      nombre: "",
      apellido: "",
      correo: "",
      telefono: "",
      whatsapp_id: "",
      instagram_handle: "",
      facebook_psid: "",
      organizacion_aliada: null,
      cargo: "",
      ciudad: "",
      pais: "",
      canal_origen: "manual",
      propietario: null,
      etiquetas_ids: [],
      habeas_data_estado: "pendiente",
      habeas_data_canal: "manual",
      habeas_data_nota: "",
      notas: "",
      campos_dinamicos: {},
    },
  });

  useEffect(() => {
    if (!open) return;
    const existingDyn =
      contact?.campos_dinamicos && typeof contact.campos_dinamicos === "object"
        ? (contact.campos_dinamicos as Record<string, unknown>)
        : undefined;

    reset({
      nombre: contact?.nombre ?? "",
      apellido: contact?.apellido ?? "",
      correo: contact?.correo ?? "",
      telefono: contact?.telefono ?? "",
      whatsapp_id: contact?.whatsapp_id ?? "",
      instagram_handle: contact?.instagram_handle ?? "",
      facebook_psid: contact?.facebook_psid ?? "",
      organizacion_aliada: contact?.organizacion_aliada ?? null,
      cargo: contact?.cargo ?? "",
      ciudad: contact?.ciudad ?? "",
      pais: contact?.pais ?? "",
      canal_origen: contact?.canal_origen || "manual",
      propietario: contact?.propietario ?? null,
      etiquetas_ids: contact?.etiquetas_detalle?.map((t) => t.id) ?? [],
      habeas_data_estado: contact?.habeas_data_estado ?? "pendiente",
      habeas_data_canal: contact?.habeas_data_canal || "manual",
      habeas_data_nota: contact?.habeas_data_nota ?? "",
      notas: contact?.notas ?? "",
      campos_dinamicos: buildInitialDynamicValues(customFields, existingDyn),
    });
  }, [open, contact, customFields, reset]);

  const mutation = useMutation({
    mutationFn: async (values: ContactFormValues) => {
      const cleanedDynamic: Record<string, unknown> = {};
      for (const def of customFields) {
        if (def.activo === false) continue;
        const val = values.campos_dinamicos[def.clave];
        if (def.tipo === "booleano") {
          cleanedDynamic[def.clave] = Boolean(val);
        } else if (def.tipo === "fecha") {
          const strVal = typeof val === "string" ? val.trim() : "";
          if (strVal) {
            const iso = displayDateToIso(strVal);
            if (!iso) {
              throw {
                detail: `Fecha inválida en "${def.etiqueta}". Usa formato dd/mm/yyyy.`,
              };
            }
            cleanedDynamic[def.clave] = iso;
          }
        } else if (def.tipo === "numero") {
          if (val !== "" && val !== null && val !== undefined) {
            cleanedDynamic[def.clave] = Number(val);
          }
        } else if (val !== "" && val !== null && val !== undefined) {
          cleanedDynamic[def.clave] = val;
        }
      }

      const payload: ContactRequest = {
        nombre: values.nombre,
        apellido: values.apellido,
        correo: values.correo,
        telefono: values.telefono,
        whatsapp_id: values.whatsapp_id,
        instagram_handle: values.instagram_handle,
        facebook_psid: values.facebook_psid,
        organizacion_aliada: values.organizacion_aliada,
        cargo: values.cargo,
        ciudad: values.ciudad,
        pais: values.pais,
        canal_origen: values.canal_origen,
        propietario: values.propietario,
        etiquetas_ids: values.etiquetas_ids,
        habeas_data_estado: values.habeas_data_estado,
        habeas_data_canal: values.habeas_data_canal,
        habeas_data_nota: values.habeas_data_nota,
        notas: values.notas,
        campos_dinamicos: cleanedDynamic,
      };

      if (contact) {
        return updateContact(contact.id, payload);
      }
      return createContact(payload);
    },
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess(isEditing ? "Contacto actualizado." : "Contacto creado.");
      onSaved?.(saved);
      onClose();
    },
    onError: (err) => {
      const parsed = notifyError(err, "No se pudo guardar el contacto.");
      for (const [k, msgs] of Object.entries(parsed.fieldErrors)) {
        if (k in contactSchema.shape) {
          setError(k as keyof ContactFormValues, { message: msgs[0] });
        }
      }
    },
  });

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle sx={{ fontWeight: 750 }}>
        {isEditing ? `Editar contacto: ${contact?.nombre_completo}` : "Nuevo Contacto"}
      </DialogTitle>
      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2.5 }}>
          <Grid container spacing={2}>
            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="nombre"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Nombre *"
                    size="small"
                    fullWidth
                    error={Boolean(errors.nombre)}
                    helperText={errors.nombre?.message}
                  />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="apellido"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="Apellido" size="small" fullWidth />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="correo"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Correo electrónico"
                    type="email"
                    size="small"
                    fullWidth
                    error={Boolean(errors.correo)}
                    helperText={errors.correo?.message}
                  />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="telefono"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Teléfono"
                    placeholder="+503 7000 0000"
                    size="small"
                    fullWidth
                    error={Boolean(errors.telefono)}
                    helperText={errors.telefono?.message}
                  />
                )}
              />
            </Grid>
          </Grid>

          <Divider />
          <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
            Canales Omnicanal y Organización
          </Typography>

          <Grid container spacing={2}>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="whatsapp_id"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="WhatsApp ID" size="small" fullWidth />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="instagram_handle"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Instagram (@usuario)"
                    size="small"
                    fullWidth
                  />
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="facebook_psid"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="Messenger PSID" size="small" fullWidth />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="organizacion_aliada"
                control={control}
                render={({ field }) => (
                  <Autocomplete
                    size="small"
                    options={alliedOrgs}
                    getOptionLabel={(o) => (o.siglas ? `${o.nombre} (${o.siglas})` : o.nombre)}
                    value={alliedOrgs.find((o) => o.id === field.value) ?? null}
                    onChange={(_, val) => field.onChange(val ? val.id : null)}
                    renderInput={(params) => (
                      <TextField {...params} label="Organización aliada" />
                    )}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="propietario"
                control={control}
                render={({ field }) => (
                  <Autocomplete
                    size="small"
                    options={users}
                    getOptionLabel={(u) => u.nombre_completo || u.email}
                    value={users.find((u) => u.id === field.value) ?? null}
                    onChange={(_, val) => field.onChange(val ? val.id : null)}
                    renderInput={(params) => <TextField {...params} label="Responsable" />}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="cargo"
                control={control}
                render={({ field }) => <TextField {...field} label="Cargo" size="small" fullWidth />}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="ciudad"
                control={control}
                render={({ field }) => <TextField {...field} label="Ciudad" size="small" fullWidth />}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="pais"
                control={control}
                render={({ field }) => <TextField {...field} label="País" size="small" fullWidth />}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 8 }}>
              <Controller
                name="etiquetas_ids"
                control={control}
                render={({ field }) => (
                  <Autocomplete
                    multiple
                    size="small"
                    options={tags}
                    getOptionLabel={(t) => t.nombre}
                    value={tags.filter((t) => field.value.includes(t.id))}
                    onChange={(_, selected) => field.onChange(selected.map((s) => s.id))}
                    renderValue={(selected, getTagProps) =>
                      selected.map((opt, idx) => (
                        <Chip
                          {...getTagProps({ index: idx })}
                          key={opt.id}
                          label={opt.nombre}
                          size="small"
                          sx={{
                            bgcolor: opt.color ? `${opt.color}22` : undefined,
                            borderColor: opt.color || undefined,
                          }}
                          variant="outlined"
                        />
                      ))
                    }
                    renderInput={(params) => <TextField {...params} label="Etiquetas" />}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="canal_origen"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="Canal de origen" size="small" fullWidth />
                )}
              />
            </Grid>
          </Grid>

          <Divider />
          <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
            Consentimiento Habeas Data
          </Typography>
          <Grid container spacing={2}>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="habeas_data_estado"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth size="small">
                    <InputLabel>Estado Habeas Data</InputLabel>
                    <Select
                      label="Estado Habeas Data"
                      value={field.value}
                      onChange={(e) => field.onChange(e.target.value as HabeasDataEstado)}
                    >
                      {Object.entries(HABEAS_DATA_META).map(([key, meta]) => (
                        <MenuItem key={key} value={key}>
                          {meta.label}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="habeas_data_canal"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth size="small">
                    <InputLabel>Canal de autorización</InputLabel>
                    <Select label="Canal de autorización" {...field}>
                      {HABEAS_CANALES.map((c) => (
                        <MenuItem key={c.value} value={c.value}>
                          {c.label}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                )}
              />
            </Grid>
            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="habeas_data_nota"
                control={control}
                render={({ field }) => (
                  <TextField {...field} label="Nota / evidencia" size="small" fullWidth />
                )}
              />
            </Grid>
          </Grid>

          <DynamicFieldsRenderer definitions={customFields} control={control} />

          <Controller
            name="notas"
            control={control}
            render={({ field }) => (
              <TextField {...field} label="Notas generales" multiline minRows={2} fullWidth />
            )}
          />
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button type="submit" variant="contained" disabled={mutation.isPending}>
            {mutation.isPending ? "Guardando..." : isEditing ? "Guardar cambios" : "Crear contacto"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
