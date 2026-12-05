"use client";

import { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormControlLabel,
  Grid,
  IconButton,
  InputLabel,
  MenuItem,
  Select,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { Edit2, Plus, SlidersHorizontal, Tag, Trash2 } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import {
  createContactTag,
  createCustomFieldDefinition,
  deleteContactTag,
  deleteCustomFieldDefinition,
  listContactTags,
  listCustomFieldDefinitions,
  updateContactTag,
  updateCustomFieldDefinition,
} from "../api";
import { CUSTOM_FIELD_TIPO_LABELS, ENTIDAD_LABELS } from "../constants";
import type {
  ContactTag,
  CustomFieldDefinition,
  CustomFieldEntidad,
  CustomFieldTipo,
} from "../types";

const tagSchema = z.object({
  nombre: z.string().trim().min(1, "El nombre es obligatorio."),
  color: z.string().regex(/^#[0-9A-Fa-f]{6}$/, "Color hexadecimal inválido."),
  descripcion: z.string(),
});

type TagFormValues = z.infer<typeof tagSchema>;

const fieldDefSchema = z.object({
  entidad: z.enum(["contacto", "organizacion_aliada"]),
  clave: z
    .string()
    .trim()
    .min(1, "La clave es obligatoria.")
    .regex(/^[a-z0-9_-]+$/, "Solo minúsculas, números, guion y guion bajo."),
  etiqueta: z.string().trim().min(1, "La etiqueta visible es obligatoria."),
  tipo: z.enum([
    "texto",
    "numero",
    "fecha",
    "booleano",
    "seleccion",
    "correo",
    "telefono",
    "url",
  ]),
  opcionesTexto: z.string(),
  requerido: z.boolean(),
  orden: z.number().int().min(0),
  activo: z.boolean(),
});

type FieldDefFormValues = z.infer<typeof fieldDefSchema>;

export function TagsAndFieldsTab() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canCreateTag = hasPermission(PERMISOS.contactos.contacto.crear);
  const canEdit = hasPermission(PERMISOS.contactos.contacto.editar);
  const canDelete = hasPermission(PERMISOS.contactos.contacto.eliminar);

  const [tagDialogOpen, setTagDialogOpen] = useState(false);
  const [editingTag, setEditingTag] = useState<ContactTag | null>(null);

  const [fieldDialogOpen, setFieldDialogOpen] = useState(false);
  const [editingField, setEditingField] = useState<CustomFieldDefinition | null>(null);

  const { data: tagsData, isLoading: tagsLoading } = useQuery({
    queryKey: ["contacts", "tags"],
    queryFn: () => listContactTags(),
  });

  const { data: fieldsData, isLoading: fieldsLoading } = useQuery({
    queryKey: ["contacts", "custom-fields", "all"],
    queryFn: () => listCustomFieldDefinitions(),
  });

  const tagForm = useForm<TagFormValues>({
    resolver: zodResolver(tagSchema),
    defaultValues: { nombre: "", color: "#0d9488", descripcion: "" },
  });

  useEffect(() => {
    if (!tagDialogOpen) return;
    tagForm.reset({
      nombre: editingTag?.nombre ?? "",
      color: editingTag?.color || "#0d9488",
      descripcion: editingTag?.descripcion ?? "",
    });
  }, [tagDialogOpen, editingTag, tagForm]);

  const fieldForm = useForm<FieldDefFormValues>({
    resolver: zodResolver(fieldDefSchema),
    defaultValues: {
      entidad: "contacto",
      clave: "",
      etiqueta: "",
      tipo: "texto",
      opcionesTexto: "",
      requerido: false,
      orden: 0,
      activo: true,
    },
  });

  const watchedTipo = fieldForm.watch("tipo");

  useEffect(() => {
    if (!fieldDialogOpen) return;
    const opts = Array.isArray(editingField?.opciones)
      ? editingField.opciones.map(String).join(", ")
      : "";
    fieldForm.reset({
      entidad: editingField?.entidad ?? "contacto",
      clave: editingField?.clave ?? "",
      etiqueta: editingField?.etiqueta ?? "",
      tipo: editingField?.tipo ?? "texto",
      opcionesTexto: opts,
      requerido: editingField?.requerido ?? false,
      orden: editingField?.orden ?? 0,
      activo: editingField?.activo ?? true,
    });
  }, [fieldDialogOpen, editingField, fieldForm]);

  const saveTagMutation = useMutation({
    mutationFn: (v: TagFormValues) =>
      editingTag ? updateContactTag(editingTag.id, v) : createContactTag(v),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts", "tags"] });
      notifySuccess(editingTag ? "Etiqueta actualizada." : "Etiqueta creada.");
      setTagDialogOpen(false);
    },
    onError: (err) => notifyError(err, "No se pudo guardar la etiqueta."),
  });

  const deleteTagMutation = useMutation({
    mutationFn: (id: number) => deleteContactTag(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts", "tags"] });
      notifySuccess("Etiqueta eliminada.");
    },
    onError: (err) => notifyError(err, "No se pudo eliminar la etiqueta."),
  });

  const saveFieldMutation = useMutation({
    mutationFn: (v: FieldDefFormValues) => {
      const opciones =
        v.tipo === "seleccion"
          ? v.opcionesTexto
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean)
          : [];
      const payload = {
        entidad: v.entidad,
        clave: v.clave,
        etiqueta: v.etiqueta,
        tipo: v.tipo,
        opciones,
        requerido: v.requerido,
        orden: v.orden,
        activo: v.activo,
      };
      return editingField
        ? updateCustomFieldDefinition(editingField.id, payload)
        : createCustomFieldDefinition(payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts", "custom-fields"] });
      notifySuccess(editingField ? "Campo dinámico actualizado." : "Campo dinámico creado.");
      setFieldDialogOpen(false);
    },
    onError: (err) => notifyError(err, "No se pudo guardar el campo dinámico."),
  });

  const deleteFieldMutation = useMutation({
    mutationFn: (id: number) => deleteCustomFieldDefinition(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts", "custom-fields"] });
      notifySuccess("Campo dinámico eliminado.");
    },
    onError: (err) => notifyError(err, "No se pudo eliminar el campo dinámico."),
  });

  const tags = tagsData?.results ?? [];
  const fields = fieldsData?.results ?? [];

  return (
    <Grid container spacing={2.5}>
      <Grid size={{ xs: 12, lg: 5 }}>
        <Card variant="outlined">
          <CardContent sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <Tag size={18} />
                <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                  Etiquetas de Segmentación
                </Typography>
              </Box>
              {canCreateTag && (
                <Button
                  size="small"
                  variant="contained"
                  startIcon={<Plus size={15} />}
                  onClick={() => {
                    setEditingTag(null);
                    setTagDialogOpen(true);
                  }}
                >
                  Nueva
                </Button>
              )}
            </Box>

            {tagsLoading ? (
              <Skeleton variant="rounded" height={180} />
            ) : tags.length === 0 ? (
              <Typography variant="body2" color="text.secondary" sx={{ py: 3, textAlign: "center" }}>
                Aún no hay etiquetas creadas.
              </Typography>
            ) : (
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Etiqueta</TableCell>
                    <TableCell align="center">Contactos</TableCell>
                    <TableCell align="right">Acciones</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {tags.map((t) => (
                    <TableRow key={t.id} hover>
                      <TableCell>
                        <Chip
                          size="small"
                          label={t.nombre}
                          sx={{
                            bgcolor: t.color ? `${t.color}22` : undefined,
                            borderColor: t.color || undefined,
                          }}
                          variant="outlined"
                        />
                        {t.descripcion && (
                          <Typography
                            variant="caption"
                            color="text.secondary"
                            sx={{ display: "block", mt: 0.25 }}
                          >
                            {t.descripcion}
                          </Typography>
                        )}
                      </TableCell>
                      <TableCell align="center">{t.contactos_count ?? 0}</TableCell>
                      <TableCell align="right">
                        {canEdit && (
                          <Tooltip title="Editar">
                            <IconButton
                              size="small"
                              onClick={() => {
                                setEditingTag(t);
                                setTagDialogOpen(true);
                              }}
                            >
                              <Edit2 size={14} />
                            </IconButton>
                          </Tooltip>
                        )}
                        {canDelete && (
                          <Tooltip title="Eliminar">
                            <IconButton
                              size="small"
                              color="error"
                              onClick={() => {
                                if (window.confirm(`¿Eliminar etiqueta "${t.nombre}"?`)) {
                                  deleteTagMutation.mutate(t.id);
                                }
                              }}
                            >
                              <Trash2 size={14} />
                            </IconButton>
                          </Tooltip>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </Grid>

      <Grid size={{ xs: 12, lg: 7 }}>
        <Card variant="outlined">
          <CardContent sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <SlidersHorizontal size={18} />
                <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                  Campos Dinámicos (PostgreSQL)
                </Typography>
              </Box>
              {canEdit && (
                <Button
                  size="small"
                  variant="contained"
                  startIcon={<Plus size={15} />}
                  onClick={() => {
                    setEditingField(null);
                    setFieldDialogOpen(true);
                  }}
                >
                  Nuevo campo
                </Button>
              )}
            </Box>

            {fieldsLoading ? (
              <Skeleton variant="rounded" height={180} />
            ) : fields.length === 0 ? (
              <Typography variant="body2" color="text.secondary" sx={{ py: 3, textAlign: "center" }}>
                Sin campos dinámicos configurados.
              </Typography>
            ) : (
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Campo</TableCell>
                    <TableCell>Entidad</TableCell>
                    <TableCell>Tipo</TableCell>
                    <TableCell>Req.</TableCell>
                    <TableCell>Estado</TableCell>
                    <TableCell align="right">Acciones</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {fields.map((f) => (
                    <TableRow key={f.id} hover>
                      <TableCell>
                        <Typography variant="body2" sx={{ fontWeight: 650 }}>
                          {f.etiqueta}
                        </Typography>
                        <Typography variant="caption" color="text.secondary">
                          <code>{f.clave}</code>
                        </Typography>
                      </TableCell>
                      <TableCell>
                        {ENTIDAD_LABELS[f.entidad ?? "contacto"]}
                      </TableCell>
                      <TableCell>{CUSTOM_FIELD_TIPO_LABELS[f.tipo ?? "texto"]}</TableCell>
                      <TableCell>{f.requerido ? "Sí" : "No"}</TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          color={f.activo !== false ? "success" : "default"}
                          label={f.activo !== false ? "Activo" : "Inactivo"}
                        />
                      </TableCell>
                      <TableCell align="right">
                        {canEdit && (
                          <Tooltip title="Editar">
                            <IconButton
                              size="small"
                              onClick={() => {
                                setEditingField(f);
                                setFieldDialogOpen(true);
                              }}
                            >
                              <Edit2 size={14} />
                            </IconButton>
                          </Tooltip>
                        )}
                        {canDelete && (
                          <Tooltip title="Eliminar">
                            <IconButton
                              size="small"
                              color="error"
                              onClick={() => {
                                if (window.confirm(`¿Eliminar campo "${f.etiqueta}"?`)) {
                                  deleteFieldMutation.mutate(f.id);
                                }
                              }}
                            >
                              <Trash2 size={14} />
                            </IconButton>
                          </Tooltip>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </Grid>

      {/* Dialog Etiqueta */}
      <Dialog open={tagDialogOpen} onClose={() => setTagDialogOpen(false)} fullWidth maxWidth="xs">
        <DialogTitle sx={{ fontWeight: 750 }}>
          {editingTag ? "Editar etiqueta" : "Nueva etiqueta"}
        </DialogTitle>
        <Box component="form" onSubmit={tagForm.handleSubmit((v) => saveTagMutation.mutate(v))}>
          <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <Controller
              name="nombre"
              control={tagForm.control}
              render={({ field, fieldState }) => (
                <TextField
                  {...field}
                  label="Nombre *"
                  size="small"
                  fullWidth
                  error={Boolean(fieldState.error)}
                  helperText={fieldState.error?.message}
                />
              )}
            />
            <Controller
              name="color"
              control={tagForm.control}
              render={({ field, fieldState }) => (
                <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
                  <input
                    type="color"
                    value={field.value}
                    onChange={(e) => field.onChange(e.target.value)}
                    style={{ width: 42, height: 36, border: "none", background: "transparent" }}
                  />
                  <TextField
                    {...field}
                    label="Color Hex"
                    size="small"
                    fullWidth
                    error={Boolean(fieldState.error)}
                    helperText={fieldState.error?.message}
                  />
                </Box>
              )}
            />
            <Controller
              name="descripcion"
              control={tagForm.control}
              render={({ field }) => (
                <TextField {...field} label="Descripción" size="small" fullWidth />
              )}
            />
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setTagDialogOpen(false)}>Cancelar</Button>
            <Button type="submit" variant="contained" disabled={saveTagMutation.isPending}>
              Guardar
            </Button>
          </DialogActions>
        </Box>
      </Dialog>

      {/* Dialog Campo Dinámico */}
      <Dialog open={fieldDialogOpen} onClose={() => setFieldDialogOpen(false)} fullWidth maxWidth="sm">
        <DialogTitle sx={{ fontWeight: 750 }}>
          {editingField ? "Editar campo dinámico" : "Nuevo campo dinámico"}
        </DialogTitle>
        <Box component="form" onSubmit={fieldForm.handleSubmit((v) => saveFieldMutation.mutate(v))}>
          <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Controller
                  name="entidad"
                  control={fieldForm.control}
                  render={({ field }) => (
                    <FormControl fullWidth size="small" disabled={Boolean(editingField)}>
                      <InputLabel>Entidad</InputLabel>
                      <Select
                        label="Entidad"
                        value={field.value}
                        onChange={(e) => field.onChange(e.target.value as CustomFieldEntidad)}
                      >
                        {Object.entries(ENTIDAD_LABELS).map(([k, lbl]) => (
                          <MenuItem key={k} value={k}>
                            {lbl}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  )}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Controller
                  name="tipo"
                  control={fieldForm.control}
                  render={({ field }) => (
                    <FormControl fullWidth size="small">
                      <InputLabel>Tipo de dato</InputLabel>
                      <Select
                        label="Tipo de dato"
                        value={field.value}
                        onChange={(e) => field.onChange(e.target.value as CustomFieldTipo)}
                      >
                        {Object.entries(CUSTOM_FIELD_TIPO_LABELS).map(([k, lbl]) => (
                          <MenuItem key={k} value={k}>
                            {lbl}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  )}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Controller
                  name="etiqueta"
                  control={fieldForm.control}
                  render={({ field, fieldState }) => (
                    <TextField
                      {...field}
                      label="Etiqueta visible *"
                      size="small"
                      fullWidth
                      error={Boolean(fieldState.error)}
                      helperText={fieldState.error?.message}
                    />
                  )}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Controller
                  name="clave"
                  control={fieldForm.control}
                  render={({ field, fieldState }) => (
                    <TextField
                      {...field}
                      label="Clave interna (slug) *"
                      placeholder="programa_interes"
                      size="small"
                      fullWidth
                      disabled={Boolean(editingField)}
                      error={Boolean(fieldState.error)}
                      helperText={fieldState.error?.message}
                    />
                  )}
                />
              </Grid>
              {watchedTipo === "seleccion" && (
                <Grid size={{ xs: 12 }}>
                  <Controller
                    name="opcionesTexto"
                    control={fieldForm.control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="Opciones (separadas por coma) *"
                        placeholder="Educación, Salud, Voluntariado"
                        size="small"
                        fullWidth
                      />
                    )}
                  />
                </Grid>
              )}
              <Grid size={{ xs: 12, sm: 4 }}>
                <Controller
                  name="orden"
                  control={fieldForm.control}
                  render={({ field }) => (
                    <TextField
                      label="Orden"
                      type="number"
                      size="small"
                      fullWidth
                      value={field.value}
                      onChange={(e) => field.onChange(Number(e.target.value) || 0)}
                    />
                  )}
                />
              </Grid>
              <Grid size={{ xs: 6, sm: 4 }}>
                <Controller
                  name="requerido"
                  control={fieldForm.control}
                  render={({ field }) => (
                    <FormControlLabel
                      control={
                        <Checkbox checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />
                      }
                      label="Requerido"
                    />
                  )}
                />
              </Grid>
              <Grid size={{ xs: 6, sm: 4 }}>
                <Controller
                  name="activo"
                  control={fieldForm.control}
                  render={({ field }) => (
                    <FormControlLabel
                      control={
                        <Checkbox checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />
                      }
                      label="Activo"
                    />
                  )}
                />
              </Grid>
            </Grid>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setFieldDialogOpen(false)}>Cancelar</Button>
            <Button type="submit" variant="contained" disabled={saveFieldMutation.isPending}>
              Guardar campo
            </Button>
          </DialogActions>
        </Box>
      </Dialog>
    </Grid>
  );
}
