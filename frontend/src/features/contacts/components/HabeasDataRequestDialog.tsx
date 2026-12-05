"use client";

import { useEffect, useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import dayjs from "dayjs";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Autocomplete,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Skeleton,
  TextField,
  Typography,
} from "@mui/material";
import { notifyError, notifySuccess } from "@/utils/notify";
import { createHabeasRequest, listContacts } from "../api";
import { HABEAS_CANALES, HABEAS_REQUEST_TIPO_META } from "../constants";
import { displayDateToIso, isValidDisplayDate } from "../dateUtils";
import type { Contact, HabeasDataRequestTipo } from "../types";

const requestSchema = z.object({
  contacto: z.number().int().positive("Selecciona un contacto."),
  tipo: z.enum(["exportar", "anonimizar", "eliminar"]),
  formato_exportacion: z.enum(["json", "csv"]),
  canal_solicitud: z.string().trim().min(1, "Selecciona el canal."),
  solicitante_nombre: z.string().trim().max(160),
  solicitante_identificacion: z.string().trim().max(120),
  fecha_limite_display: z
    .string()
    .trim()
    .min(1, "Indica la fecha límite en formato dd/mm/yyyy.")
    .refine((val) => isValidDisplayDate(val), "Formato inválido. Usa dd/mm/yyyy."),
  motivo: z.string().trim().max(2000),
});

type RequestFormValues = z.infer<typeof requestSchema>;

interface HabeasDataRequestDialogProps {
  open: boolean;
  onClose: () => void;
  fixedContact?: Contact | null;
}

export function HabeasDataRequestDialog({
  open,
  onClose,
  fixedContact = null,
}: HabeasDataRequestDialogProps) {
  const queryClient = useQueryClient();
  const [contactSearch, setContactSearch] = useState("");

  const contactsQuery = useQuery({
    queryKey: ["contacts", "picker", contactSearch],
    queryFn: () => listContacts({ page_size: 30, search: contactSearch, incluir_archivados: true }),
    enabled: open && !fixedContact,
  });

  const defaultDeadline = dayjs().add(15, "day").format("DD/MM/YYYY");

  const {
    control,
    handleSubmit,
    reset,
    setValue,
    formState: { errors },
  } = useForm<RequestFormValues>({
    resolver: zodResolver(requestSchema),
    defaultValues: {
      contacto: fixedContact?.id ?? 0,
      tipo: "exportar",
      formato_exportacion: "json",
      canal_solicitud: "manual",
      solicitante_nombre: fixedContact?.nombre_completo ?? "",
      solicitante_identificacion: fixedContact?.correo || fixedContact?.telefono || "",
      fecha_limite_display: defaultDeadline,
      motivo: "",
    },
  });

  useEffect(() => {
    if (!open) return;
    reset({
      contacto: fixedContact?.id ?? 0,
      tipo: "exportar",
      formato_exportacion: "json",
      canal_solicitud: "manual",
      solicitante_nombre: fixedContact?.nombre_completo ?? "",
      solicitante_identificacion: fixedContact?.correo || fixedContact?.telefono || "",
      fecha_limite_display: dayjs().add(15, "day").format("DD/MM/YYYY"),
      motivo: "",
    });
  }, [open, fixedContact, reset]);

  const tipoSelected = useWatch({ control, name: "tipo" }) as HabeasDataRequestTipo;
  const contactoSelectedId = useWatch({ control, name: "contacto" });

  const mutation = useMutation({
    mutationFn: (values: RequestFormValues) => {
      const isoDate = displayDateToIso(values.fecha_limite_display);
      return createHabeasRequest({
        contacto: values.contacto,
        tipo: values.tipo,
        formato_exportacion: values.tipo === "exportar" ? values.formato_exportacion : "",
        canal_solicitud: values.canal_solicitud,
        solicitante_nombre: values.solicitante_nombre,
        solicitante_identificacion: values.solicitante_identificacion,
        fecha_limite: isoDate || undefined,
        motivo: values.motivo,
      });
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess(`Solicitud ${created.codigo} creada en estado pendiente.`);
      onClose();
    },
    onError: (err) => notifyError(err, "No se pudo registrar la solicitud Habeas Data."),
  });

  const contactOptions = contactsQuery.data?.results ?? [];
  const selectedOption =
    contactOptions.find((c) => c.id === contactoSelectedId) ?? null;

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle sx={{ fontWeight: 750 }}>Nueva Solicitud Habeas Data (ARCO)</DialogTitle>
      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          {fixedContact ? (
            <Alert severity="info">
              Contacto: <strong>{fixedContact.nombre_completo}</strong>
              {fixedContact.correo ? ` · ${fixedContact.correo}` : ""}
            </Alert>
          ) : contactsQuery.isLoading && contactOptions.length === 0 ? (
            <Skeleton variant="rounded" height={40} />
          ) : (
            <Autocomplete
              options={contactOptions}
              value={selectedOption}
              loading={contactsQuery.isLoading}
              getOptionLabel={(opt) =>
                `${opt.nombre_completo}${opt.correo ? ` (${opt.correo})` : opt.telefono ? ` (${opt.telefono})` : ""}`
              }
              onInputChange={(_, val) => setContactSearch(val)}
              onChange={(_, val) => {
                setValue("contacto", val?.id ?? 0, { shouldValidate: true });
                if (val) {
                  setValue("solicitante_nombre", val.nombre_completo);
                  setValue("solicitante_identificacion", val.correo || val.telefono || "");
                }
              }}
              renderInput={(params) => (
                <TextField
                  {...params}
                  label="Contacto"
                  size="small"
                  placeholder="Buscar por nombre, correo o teléfono..."
                  error={Boolean(errors.contacto)}
                  helperText={errors.contacto?.message}
                />
              )}
            />
          )}

          <Controller
            name="tipo"
            control={control}
            render={({ field }) => (
              <FormControl fullWidth size="small">
                <InputLabel>Tipo de solicitud</InputLabel>
                <Select label="Tipo de solicitud" {...field}>
                  {Object.entries(HABEAS_REQUEST_TIPO_META).map(([key, meta]) => (
                    <MenuItem key={key} value={key}>
                      {meta.label} — {meta.description}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            )}
          />

          {tipoSelected === "eliminar" && (
            <Alert severity="warning">
              La eliminación definitiva requiere aprobación previa y borrará el contacto, sus
              conversaciones y casos asociados al ejecutarse.
            </Alert>
          )}
          {tipoSelected === "anonimizar" && (
            <Alert severity="info">
              La anonimización reemplaza los datos personales por un identificador anónimo,
              conservando métricas agregadas de casos.
            </Alert>
          )}

          {tipoSelected === "exportar" && (
            <Controller
              name="formato_exportacion"
              control={control}
              render={({ field }) => (
                <FormControl fullWidth size="small">
                  <InputLabel>Formato de exportación</InputLabel>
                  <Select label="Formato de exportación" {...field}>
                    <MenuItem value="json">JSON completo (.json)</MenuItem>
                    <MenuItem value="csv">CSV legible (.csv con fechas dd/mm/yyyy)</MenuItem>
                  </Select>
                </FormControl>
              )}
            />
          )}

          <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap" }}>
            <Controller
              name="canal_solicitud"
              control={control}
              render={({ field }) => (
                <FormControl size="small" sx={{ flex: 1, minWidth: 180 }}>
                  <InputLabel>Canal de recepción</InputLabel>
                  <Select label="Canal de recepción" {...field}>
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
              name="fecha_limite_display"
              control={control}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Fecha límite (dd/mm/yyyy)"
                  placeholder="dd/mm/yyyy"
                  size="small"
                  sx={{ flex: 1, minWidth: 180 }}
                  error={Boolean(errors.fecha_limite_display)}
                  helperText={errors.fecha_limite_display?.message || "Plazo legal de respuesta"}
                />
              )}
            />
          </Box>

          <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
            <Typography variant="caption" color="text.secondary">
              Atajo de plazo:
            </Typography>
            {[5, 10, 15, 30].map((dias) => (
              <Chip
                key={dias}
                size="small"
                variant="outlined"
                label={`+${dias} días`}
                onClick={() =>
                  setValue(
                    "fecha_limite_display",
                    dayjs().add(dias, "day").format("DD/MM/YYYY"),
                    { shouldValidate: true },
                  )
                }
              />
            ))}
          </Box>

          <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap" }}>
            <Controller
              name="solicitante_nombre"
              control={control}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Nombre del solicitante"
                  size="small"
                  sx={{ flex: 1, minWidth: 200 }}
                />
              )}
            />
            <Controller
              name="solicitante_identificacion"
              control={control}
              render={({ field }) => (
                <TextField
                  {...field}
                  label="Verificación (DUI / Correo / Teléfono)"
                  size="small"
                  sx={{ flex: 1, minWidth: 200 }}
                />
              )}
            />
          </Box>

          <Controller
            name="motivo"
            control={control}
            render={({ field }) => (
              <TextField
                {...field}
                label="Motivo y evidencia de la solicitud"
                multiline
                minRows={3}
                placeholder="Detalle de la solicitud ARCO recibida..."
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
            {mutation.isPending ? "Registrando..." : "Crear solicitud"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
