"use client";

import { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Autocomplete,
  Box,
  Button,
  Chip,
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
import { listContacts } from "@/features/contacts/api";
import {
  combineDisplayDateTimeToIso,
  isValidDisplayDate,
  splitIsoDateTime,
} from "@/features/contacts/dateUtils";
import type {
  AlliedOrganization,
  ContactTag,
  UserOption,
} from "@/features/contacts/types";
import { notifyError, notifySuccess } from "@/utils/notify";
import { createCase, updateCase } from "../api";
import { PRIORIDAD_META } from "../constants";
import type { Board, Case, CasePrioridad, CaseRequest, DepartmentOption } from "../types";

const caseSchema = z.object({
  titulo: z.string().trim().min(1, "El título es obligatorio."),
  descripcion: z.string(),
  tablero: z.number().min(1, "Selecciona un tablero."),
  etapa: z.number().min(1, "Selecciona una etapa."),
  contacto: z.number().min(1, "Selecciona un contacto."),
  organizacion_aliada: z.number().nullable(),
  departamento: z.number().nullable(),
  asignado_a: z.number().nullable(),
  prioridad: z.enum(["baja", "media", "alta", "urgente"]),
  canal_origen: z.string(),
  fecha_limite_fecha: z
    .string()
    .refine((v) => isValidDisplayDate(v), "Formato inválido. Usa dd/mm/yyyy."),
  fecha_limite_hora: z.string(),
  etiquetas_ids: z.array(z.number()),
});

type CaseFormValues = z.infer<typeof caseSchema>;

interface CaseFormDialogProps {
  open: boolean;
  onClose: () => void;
  editingCase?: Case | null;
  boards: Board[];
  defaultBoardId?: number;
  defaultStageId?: number;
  alliedOrgs: AlliedOrganization[];
  departments: DepartmentOption[];
  users: UserOption[];
  tags: ContactTag[];
  onSaved?: (c: Case) => void;
}

export function CaseFormDialog({
  open,
  onClose,
  editingCase,
  boards,
  defaultBoardId,
  defaultStageId,
  alliedOrgs,
  departments,
  users,
  tags,
  onSaved,
}: CaseFormDialogProps) {
  const queryClient = useQueryClient();
  const isEditing = Boolean(editingCase);
  const [contactSearch, setContactSearch] = useState("");

  const contactsQuery = useQuery({
    queryKey: ["contacts", "picker", contactSearch],
    queryFn: () => listContacts({ page: 1, page_size: 40, search: contactSearch }),
    enabled: open,
  });

  const {
    control,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors },
  } = useForm<CaseFormValues>({
    resolver: zodResolver(caseSchema),
    defaultValues: {
      titulo: "",
      descripcion: "",
      tablero: 0,
      etapa: 0,
      contacto: 0,
      organizacion_aliada: null,
      departamento: null,
      asignado_a: null,
      prioridad: "media",
      canal_origen: "manual",
      fecha_limite_fecha: "",
      fecha_limite_hora: "",
      etiquetas_ids: [],
    },
  });

  const selectedBoardId = watch("tablero");
  const selectedBoard = boards.find((b) => b.id === selectedBoardId);
  const availableStages = (selectedBoard?.etapas ?? []).filter((s) => s.activo !== false);

  useEffect(() => {
    if (!open) return;
    const initBoardId = editingCase?.tablero ?? defaultBoardId ?? boards[0]?.id ?? 0;
    const boardObj = boards.find((b) => b.id === initBoardId);
    const activeStages = (boardObj?.etapas ?? []).filter((s) => s.activo !== false);
    const initStageId =
      editingCase?.etapa ??
      defaultStageId ??
      activeStages.find((s) => s.es_inicial)?.id ??
      activeStages[0]?.id ??
      0;

    const split = splitIsoDateTime(editingCase?.fecha_limite);

    reset({
      titulo: editingCase?.titulo ?? "",
      descripcion: editingCase?.descripcion ?? "",
      tablero: initBoardId,
      etapa: initStageId,
      contacto: editingCase?.contacto ?? 0,
      organizacion_aliada: editingCase?.organizacion_aliada ?? null,
      departamento: editingCase?.departamento ?? null,
      asignado_a: editingCase?.asignado_a ?? null,
      prioridad: editingCase?.prioridad ?? "media",
      canal_origen: editingCase?.canal_origen || "manual",
      fecha_limite_fecha: split.date,
      fecha_limite_hora: split.time,
      etiquetas_ids: editingCase?.etiquetas_detalle?.map((t) => t.id) ?? [],
    });
  }, [open, editingCase, boards, defaultBoardId, defaultStageId, reset]);

  const mutation = useMutation({
    mutationFn: async (values: CaseFormValues) => {
      let fechaLimite: string | null = null;
      if (values.fecha_limite_fecha.trim()) {
        fechaLimite = combineDisplayDateTimeToIso(
          values.fecha_limite_fecha,
          values.fecha_limite_hora,
        );
        if (!fechaLimite) {
          throw { detail: "La fecha límite es inválida. Usa formato dd/mm/yyyy." };
        }
      }

      const payload: CaseRequest = {
        titulo: values.titulo,
        descripcion: values.descripcion,
        tablero: values.tablero,
        etapa: values.etapa,
        contacto: values.contacto,
        organizacion_aliada: values.organizacion_aliada,
        departamento: values.departamento,
        asignado_a: values.asignado_a,
        prioridad: values.prioridad,
        canal_origen: values.canal_origen,
        fecha_limite: fechaLimite,
        etiquetas_ids: values.etiquetas_ids,
      };
      if (editingCase) {
        return updateCase(editingCase.id, payload);
      }
      return createCase(payload);
    },
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess(isEditing ? "Caso actualizado." : `Caso ${saved.codigo} creado.`);
      onSaved?.(saved);
      onClose();
    },
    onError: (err) => notifyError(err, "No se pudo guardar el caso."),
  });

  const contactOptions: {
    id: number;
    nombre_completo: string;
    correo?: string;
    telefono?: string;
    organizacion_aliada?: number | null;
  }[] = contactsQuery.data?.results ?? [];
  const currentContactId = watch("contacto");
  const selectedContactObj =
    contactOptions.find((c) => c.id === currentContactId) ??
    (editingCase && editingCase.contacto === currentContactId
      ? {
          id: editingCase.contacto,
          nombre_completo: editingCase.contacto_nombre,
          correo: editingCase.contacto_correo,
          telefono: editingCase.contacto_telefono,
          organizacion_aliada: editingCase.organizacion_aliada,
        }
      : null);

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle sx={{ fontWeight: 750 }}>
        {isEditing ? `Editar Caso ${editingCase?.codigo}` : "Nuevo Caso de Seguimiento"}
      </DialogTitle>
      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Grid container spacing={2}>
            <Grid size={{ xs: 12 }}>
              <Controller
                name="titulo"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Título del caso / solicitud *"
                    size="small"
                    fullWidth
                    error={Boolean(errors.titulo)}
                    helperText={errors.titulo?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="tablero"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth size="small" error={Boolean(errors.tablero)}>
                    <InputLabel>Tablero *</InputLabel>
                    <Select
                      label="Tablero *"
                      value={field.value || ""}
                      onChange={(e) => {
                        const newBoardId = Number(e.target.value);
                        field.onChange(newBoardId);
                        const b = boards.find((x) => x.id === newBoardId);
                        const stages = (b?.etapas ?? []).filter((s) => s.activo !== false);
                        const firstStage = stages.find((s) => s.es_inicial) ?? stages[0];
                        setValue("etapa", firstStage?.id ?? 0);
                      }}
                    >
                      {boards.map((b) => (
                        <MenuItem key={b.id} value={b.id}>
                          {b.nombre}
                        </MenuItem>
                      ))}
                    </Select>
                    {errors.tablero && <FormHelperText>{errors.tablero.message}</FormHelperText>}
                  </FormControl>
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="etapa"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth size="small" error={Boolean(errors.etapa)}>
                    <InputLabel>Etapa *</InputLabel>
                    <Select
                      label="Etapa *"
                      value={field.value || ""}
                      onChange={(e) => field.onChange(Number(e.target.value))}
                    >
                      {availableStages.map((s) => (
                        <MenuItem key={s.id} value={s.id}>
                          {s.nombre}
                        </MenuItem>
                      ))}
                    </Select>
                    {errors.etapa && <FormHelperText>{errors.etapa.message}</FormHelperText>}
                  </FormControl>
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 6 }}>
              <Controller
                name="contacto"
                control={control}
                render={({ field }) => (
                  <Autocomplete
                    size="small"
                    options={contactOptions}
                    loading={contactsQuery.isLoading}
                    getOptionLabel={(c) =>
                      `${c.nombre_completo}${c.telefono ? ` · ${c.telefono}` : c.correo ? ` · ${c.correo}` : ""}`
                    }
                    isOptionEqualToValue={(a, b) => a.id === b.id}
                    value={selectedContactObj}
                    onInputChange={(_, v) => setContactSearch(v)}
                    onChange={(_, val) => {
                      field.onChange(val ? val.id : 0);
                      if (val?.organizacion_aliada && !watch("organizacion_aliada")) {
                        setValue("organizacion_aliada", val.organizacion_aliada);
                      }
                    }}
                    renderInput={(params) => (
                      <TextField
                        {...params}
                        label="Contacto *"
                        error={Boolean(errors.contacto)}
                        helperText={errors.contacto?.message}
                      />
                    )}
                  />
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
                    getOptionLabel={(o) => o.nombre}
                    value={alliedOrgs.find((o) => o.id === field.value) ?? null}
                    onChange={(_, val) => field.onChange(val ? val.id : null)}
                    renderInput={(params) => (
                      <TextField {...params} label="Organización aliada" />
                    )}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="departamento"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth size="small">
                    <InputLabel>Área / Departamento</InputLabel>
                    <Select
                      label="Área / Departamento"
                      value={field.value ?? ""}
                      onChange={(e) => {
                        const raw = String(e.target.value);
                        field.onChange(raw === "" ? null : Number(raw));
                      }}
                    >
                      <MenuItem value="">Sin área</MenuItem>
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

            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="asignado_a"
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
                name="prioridad"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth size="small">
                    <InputLabel>Prioridad</InputLabel>
                    <Select
                      label="Prioridad"
                      value={field.value}
                      onChange={(e) => field.onChange(e.target.value as CasePrioridad)}
                    >
                      {Object.entries(PRIORIDAD_META).map(([k, meta]) => (
                        <MenuItem key={k} value={k}>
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
                name="fecha_limite_fecha"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Fecha límite (dd/mm/yyyy)"
                    placeholder="dd/mm/yyyy"
                    size="small"
                    fullWidth
                    error={Boolean(errors.fecha_limite_fecha)}
                    helperText={errors.fecha_limite_fecha?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, sm: 4 }}>
              <Controller
                name="fecha_limite_hora"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Hora límite (HH:mm)"
                    placeholder="17:00"
                    size="small"
                    fullWidth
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

            <Grid size={{ xs: 12 }}>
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
                    onChange={(_, sel) => field.onChange(sel.map((x) => x.id))}
                    renderValue={(selected, getTagProps) =>
                      selected.map((opt, idx) => (
                        <Chip
                          {...getTagProps({ index: idx })}
                          key={opt.id}
                          label={opt.nombre}
                          size="small"
                          variant="outlined"
                          sx={{
                            bgcolor: opt.color ? `${opt.color}22` : undefined,
                            borderColor: opt.color || undefined,
                          }}
                        />
                      ))
                    }
                    renderInput={(params) => <TextField {...params} label="Etiquetas" />}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12 }}>
              <Controller
                name="descripcion"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Descripción del caso"
                    multiline
                    minRows={3}
                    fullWidth
                  />
                )}
              />
            </Grid>
          </Grid>
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button type="submit" variant="contained" disabled={mutation.isPending}>
            {mutation.isPending ? "Guardando..." : isEditing ? "Guardar cambios" : "Crear caso"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
