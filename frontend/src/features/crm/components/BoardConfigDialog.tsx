"use client";

import { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Box,
  Button,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  FormControlLabel,
  Grid,
  IconButton,
  InputLabel,
  MenuItem,
  Select,
  Tab,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { ArrowDown, ArrowUp, Edit2, Plus, Trash2 } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import {
  createActivityType,
  createBoard,
  createBoardStage,
  deleteActivityType,
  deleteBoard,
  deleteBoardStage,
  reorderBoardStages,
  updateActivityType,
  updateBoard,
  updateBoardStage,
} from "../api";
import type { ActivityType, Board, BoardStage, DepartmentOption } from "../types";

const boardSchema = z.object({
  nombre: z.string().trim().min(1, "El nombre es obligatorio."),
  descripcion: z.string(),
  color: z.string().regex(/^#[0-9A-Fa-f]{6}$/, "Color hex inválido."),
  departamento_responsable: z.number().nullable(),
  es_predeterminado: z.boolean(),
});
type BoardFormValues = z.infer<typeof boardSchema>;

const stageSchema = z.object({
  nombre: z.string().trim().min(1, "El nombre es obligatorio."),
  color: z.string().regex(/^#[0-9A-Fa-f]{6}$/, "Color hex inválido."),
  sla_horas: z.string(),
  es_inicial: z.boolean(),
  es_cierre_exitoso: z.boolean(),
  es_cierre_descartado: z.boolean(),
});
type StageFormValues = z.infer<typeof stageSchema>;

const actTypeSchema = z.object({
  nombre: z.string().trim().min(1, "El nombre es obligatorio."),
  color: z.string().regex(/^#[0-9A-Fa-f]{6}$/, "Color hex inválido."),
  dias_defecto: z.number().int().min(0),
  orden: z.number().int().min(0),
  activo: z.boolean(),
});
type ActTypeFormValues = z.infer<typeof actTypeSchema>;

interface BoardConfigDialogProps {
  open: boolean;
  onClose: () => void;
  boards: Board[];
  selectedBoardId?: number;
  activityTypes: ActivityType[];
  departments: DepartmentOption[];
  canDelete: boolean;
}

export function BoardConfigDialog({
  open,
  onClose,
  boards,
  selectedBoardId,
  activityTypes,
  departments,
  canDelete,
}: BoardConfigDialogProps) {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState(0);
  const [editingBoard, setEditingBoard] = useState<Board | null>(null);
  const [activeBoardForStages, setActiveBoardForStages] = useState<number>(
    selectedBoardId ?? boards[0]?.id ?? 0,
  );
  const [editingStage, setEditingStage] = useState<BoardStage | null>(null);
  const [editingActType, setEditingActType] = useState<ActivityType | null>(null);

  useEffect(() => {
    if (open) {
      setActiveBoardForStages(selectedBoardId ?? boards[0]?.id ?? 0);
    }
  }, [open, selectedBoardId, boards]);

  const boardForm = useForm<BoardFormValues>({
    resolver: zodResolver(boardSchema),
    defaultValues: {
      nombre: "",
      descripcion: "",
      color: "#0d9488",
      departamento_responsable: null,
      es_predeterminado: false,
    },
  });

  const stageForm = useForm<StageFormValues>({
    resolver: zodResolver(stageSchema),
    defaultValues: {
      nombre: "",
      color: "#2563eb",
      sla_horas: "",
      es_inicial: false,
      es_cierre_exitoso: false,
      es_cierre_descartado: false,
    },
  });

  const actTypeForm = useForm<ActTypeFormValues>({
    resolver: zodResolver(actTypeSchema),
    defaultValues: {
      nombre: "",
      color: "#7c3aed",
      dias_defecto: 1,
      orden: 0,
      activo: true,
    },
  });

  const startEditBoard = (b: Board | null) => {
    setEditingBoard(b);
    boardForm.reset({
      nombre: b?.nombre ?? "",
      descripcion: b?.descripcion ?? "",
      color: b?.color || "#0d9488",
      departamento_responsable: b?.departamento_responsable ?? null,
      es_predeterminado: b?.es_predeterminado ?? false,
    });
  };

  const startEditStage = (s: BoardStage | null) => {
    setEditingStage(s);
    stageForm.reset({
      nombre: s?.nombre ?? "",
      color: s?.color || "#2563eb",
      sla_horas: s?.sla_horas ? String(s.sla_horas) : "",
      es_inicial: s?.es_inicial ?? false,
      es_cierre_exitoso: s?.es_cierre_exitoso ?? false,
      es_cierre_descartado: s?.es_cierre_descartado ?? false,
    });
  };

  const startEditActType = (t: ActivityType | null) => {
    setEditingActType(t);
    actTypeForm.reset({
      nombre: t?.nombre ?? "",
      color: t?.color || "#7c3aed",
      dias_defecto: t?.dias_defecto ?? 1,
      orden: t?.orden ?? 0,
      activo: t?.activo ?? true,
    });
  };

  const saveBoardMut = useMutation({
    mutationFn: (v: BoardFormValues) =>
      editingBoard ? updateBoard(editingBoard.id, v) : createBoard(v),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess(editingBoard ? "Tablero actualizado." : "Tablero creado.");
      startEditBoard(null);
    },
    onError: (err) => notifyError(err, "No se pudo guardar el tablero."),
  });

  const deleteBoardMut = useMutation({
    mutationFn: (id: number) => deleteBoard(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess("Tablero eliminado.");
    },
    onError: (err) => notifyError(err, "No se pudo eliminar el tablero."),
  });

  const saveStageMut = useMutation({
    mutationFn: (v: StageFormValues) => {
      const payload = {
        tablero: activeBoardForStages,
        nombre: v.nombre,
        color: v.color,
        sla_horas: v.sla_horas.trim() ? Number(v.sla_horas) : null,
        es_inicial: v.es_inicial,
        es_cierre_exitoso: v.es_cierre_exitoso,
        es_cierre_descartado: v.es_cierre_descartado,
      };
      return editingStage
        ? updateBoardStage(editingStage.id, payload)
        : createBoardStage(payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess(editingStage ? "Etapa actualizada." : "Etapa creada.");
      startEditStage(null);
    },
    onError: (err) => notifyError(err, "No se pudo guardar la etapa."),
  });

  const deleteStageMut = useMutation({
    mutationFn: (id: number) => deleteBoardStage(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess("Etapa eliminada.");
    },
    onError: (err) => notifyError(err, "No se pudo eliminar la etapa."),
  });

  const reorderMut = useMutation({
    mutationFn: (ids: number[]) => reorderBoardStages(activeBoardForStages, ids),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess("Orden de etapas guardado.");
    },
    onError: (err) => notifyError(err, "No se pudo reordenar."),
  });

  const saveActTypeMut = useMutation({
    mutationFn: (v: ActTypeFormValues) =>
      editingActType
        ? updateActivityType(editingActType.id, v)
        : createActivityType(v),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess(editingActType ? "Tipo actualizado." : "Tipo creado.");
      startEditActType(null);
    },
    onError: (err) => notifyError(err, "No se pudo guardar el tipo de actividad."),
  });

  const deleteActTypeMut = useMutation({
    mutationFn: (id: number) => deleteActivityType(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess("Tipo eliminado.");
    },
    onError: (err) => notifyError(err, "No se pudo eliminar el tipo de actividad."),
  });

  const boardForStages = boards.find((b) => b.id === activeBoardForStages);
  const stages = [...(boardForStages?.etapas ?? [])].sort((a, b) => (a.orden ?? 0) - (b.orden ?? 0));

  const moveStageOrder = (idx: number, dir: -1 | 1) => {
    const nextIdx = idx + dir;
    if (nextIdx < 0 || nextIdx >= stages.length) return;
    const copy = [...stages];
    const [moved] = copy.splice(idx, 1);
    copy.splice(nextIdx, 0, moved);
    reorderMut.mutate(copy.map((s) => s.id));
  };

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle sx={{ fontWeight: 750 }}>Configuración de Tableros, Etapas y Actividades</DialogTitle>
      <Tabs
        value={tab}
        onChange={(_, v) => setTab(v)}
        sx={{ borderBottom: 1, borderColor: "divider", px: 3 }}
      >
        <Tab label="Tableros" />
        <Tab label="Etapas Kanban" />
        <Tab label="Tipos de Actividad" />
      </Tabs>
      <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2.5 }}>
        {/* TAB 0: TABLEROS */}
        {tab === 0 && (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <Box
              component="form"
              onSubmit={boardForm.handleSubmit((v) => saveBoardMut.mutate(v))}
              sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}
            >
              <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1.5 }}>
                {editingBoard ? `Editando: ${editingBoard.nombre}` : "Nuevo Tablero"}
              </Typography>
              <Grid container spacing={1.5}>
                <Grid size={{ xs: 12, sm: 5 }}>
                  <Controller
                    name="nombre"
                    control={boardForm.control}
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
                </Grid>
                <Grid size={{ xs: 12, sm: 4 }}>
                  <Controller
                    name="departamento_responsable"
                    control={boardForm.control}
                    render={({ field }) => (
                      <FormControl fullWidth size="small">
                        <InputLabel>Área responsable</InputLabel>
                        <Select
                          label="Área responsable"
                          value={field.value ?? ""}
                          onChange={(e) => {
                            const raw = String(e.target.value);
                            field.onChange(raw === "" ? null : Number(raw));
                          }}
                        >
                          <MenuItem value="">Todas</MenuItem>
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
                <Grid size={{ xs: 12, sm: 3 }}>
                  <Controller
                    name="color"
                    control={boardForm.control}
                    render={({ field }) => (
                      <TextField {...field} label="Color Hex" size="small" fullWidth />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 12, sm: 8 }}>
                  <Controller
                    name="descripcion"
                    control={boardForm.control}
                    render={({ field }) => (
                      <TextField {...field} label="Descripción" size="small" fullWidth />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 12, sm: 4 }} sx={{ display: "flex", alignItems: "center" }}>
                  <Controller
                    name="es_predeterminado"
                    control={boardForm.control}
                    render={({ field }) => (
                      <FormControlLabel
                        control={
                          <Checkbox
                            size="small"
                            checked={field.value}
                            onChange={(e) => field.onChange(e.target.checked)}
                          />
                        }
                        label="Predeterminado"
                      />
                    )}
                  />
                </Grid>
              </Grid>
              <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 1, mt: 1.5 }}>
                {editingBoard && (
                  <Button size="small" onClick={() => startEditBoard(null)}>
                    Cancelar edición
                  </Button>
                )}
                <Button
                  type="submit"
                  size="small"
                  variant="contained"
                  startIcon={<Plus size={14} />}
                  disabled={saveBoardMut.isPending}
                >
                  {editingBoard ? "Actualizar" : "Crear tablero"}
                </Button>
              </Box>
            </Box>

            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Tablero</TableCell>
                  <TableCell>Área</TableCell>
                  <TableCell align="center">Casos</TableCell>
                  <TableCell align="right">Acciones</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {boards.map((b) => (
                  <TableRow key={b.id}>
                    <TableCell>
                      <Typography variant="body2" sx={{ fontWeight: 700 }}>
                        {b.nombre}{" "}
                        {b.es_predeterminado && (
                          <Chip size="small" label="Default" color="primary" sx={{ ml: 0.5, height: 20 }} />
                        )}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {b.descripcion || "—"}
                      </Typography>
                    </TableCell>
                    <TableCell>{b.departamento_responsable_nombre || "—"}</TableCell>
                    <TableCell align="center">{b.casos_count ?? 0}</TableCell>
                    <TableCell align="right">
                      <IconButton size="small" onClick={() => startEditBoard(b)}>
                        <Edit2 size={14} />
                      </IconButton>
                      {canDelete && (
                        <IconButton
                          size="small"
                          color="error"
                          onClick={() => {
                            if (window.confirm(`¿Eliminar tablero "${b.nombre}"?`)) {
                              deleteBoardMut.mutate(b.id);
                            }
                          }}
                        >
                          <Trash2 size={14} />
                        </IconButton>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Box>
        )}

        {/* TAB 1: ETAPAS */}
        {tab === 1 && (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <FormControl size="small" sx={{ maxWidth: 320 }}>
              <InputLabel>Tablero seleccionado</InputLabel>
              <Select
                label="Tablero seleccionado"
                value={activeBoardForStages || ""}
                onChange={(e) => {
                  setActiveBoardForStages(Number(e.target.value));
                  startEditStage(null);
                }}
              >
                {boards.map((b) => (
                  <MenuItem key={b.id} value={b.id}>
                    {b.nombre}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            <Box
              component="form"
              onSubmit={stageForm.handleSubmit((v) => saveStageMut.mutate(v))}
              sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}
            >
              <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1.5 }}>
                {editingStage ? `Editando etapa: ${editingStage.nombre}` : "Nueva Etapa"}
              </Typography>
              <Grid container spacing={1.5}>
                <Grid size={{ xs: 12, sm: 5 }}>
                  <Controller
                    name="nombre"
                    control={stageForm.control}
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
                </Grid>
                <Grid size={{ xs: 6, sm: 3 }}>
                  <Controller
                    name="color"
                    control={stageForm.control}
                    render={({ field }) => (
                      <TextField {...field} label="Color Hex" size="small" fullWidth />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 6, sm: 4 }}>
                  <Controller
                    name="sla_horas"
                    control={stageForm.control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="SLA (horas)"
                        type="number"
                        size="small"
                        fullWidth
                      />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 12 }} sx={{ display: "flex", gap: 2, flexWrap: "wrap" }}>
                  <Controller
                    name="es_inicial"
                    control={stageForm.control}
                    render={({ field }) => (
                      <FormControlLabel
                        control={
                          <Checkbox
                            size="small"
                            checked={field.value}
                            onChange={(e) => field.onChange(e.target.checked)}
                          />
                        }
                        label="Etapa inicial"
                      />
                    )}
                  />
                  <Controller
                    name="es_cierre_exitoso"
                    control={stageForm.control}
                    render={({ field }) => (
                      <FormControlLabel
                        control={
                          <Checkbox
                            size="small"
                            checked={field.value}
                            onChange={(e) => field.onChange(e.target.checked)}
                          />
                        }
                        label="Cierre exitoso"
                      />
                    )}
                  />
                  <Controller
                    name="es_cierre_descartado"
                    control={stageForm.control}
                    render={({ field }) => (
                      <FormControlLabel
                        control={
                          <Checkbox
                            size="small"
                            checked={field.value}
                            onChange={(e) => field.onChange(e.target.checked)}
                          />
                        }
                        label="Cierre descartado"
                      />
                    )}
                  />
                </Grid>
              </Grid>
              <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 1, mt: 1 }}>
                {editingStage && (
                  <Button size="small" onClick={() => startEditStage(null)}>
                    Cancelar
                  </Button>
                )}
                <Button
                  type="submit"
                  size="small"
                  variant="contained"
                  disabled={!activeBoardForStages || saveStageMut.isPending}
                >
                  {editingStage ? "Actualizar etapa" : "Agregar etapa"}
                </Button>
              </Box>
            </Box>

            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Etapa</TableCell>
                  <TableCell>SLA</TableCell>
                  <TableCell>Flags</TableCell>
                  <TableCell align="right">Orden y Acciones</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {stages.map((s, idx) => (
                  <TableRow key={s.id}>
                    <TableCell>
                      <Chip
                        size="small"
                        label={s.nombre}
                        variant="outlined"
                        sx={{
                          bgcolor: s.color ? `${s.color}22` : undefined,
                          borderColor: s.color || undefined,
                        }}
                      />
                    </TableCell>
                    <TableCell>{s.sla_horas ? `${s.sla_horas}h` : "—"}</TableCell>
                    <TableCell>
                      {[
                        s.es_inicial ? "Inicial" : null,
                        s.es_cierre_exitoso ? "Cierre éxito" : null,
                        s.es_cierre_descartado ? "Descartado" : null,
                      ]
                        .filter(Boolean)
                        .join(", ") || "Intermedia"}
                    </TableCell>
                    <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
                      <Tooltip title="Subir">
                        <span>
                          <IconButton
                            size="small"
                            disabled={idx === 0 || reorderMut.isPending}
                            onClick={() => moveStageOrder(idx, -1)}
                          >
                            <ArrowUp size={14} />
                          </IconButton>
                        </span>
                      </Tooltip>
                      <Tooltip title="Bajar">
                        <span>
                          <IconButton
                            size="small"
                            disabled={idx === stages.length - 1 || reorderMut.isPending}
                            onClick={() => moveStageOrder(idx, 1)}
                          >
                            <ArrowDown size={14} />
                          </IconButton>
                        </span>
                      </Tooltip>
                      <IconButton size="small" onClick={() => startEditStage(s)}>
                        <Edit2 size={14} />
                      </IconButton>
                      {canDelete && (
                        <IconButton
                          size="small"
                          color="error"
                          onClick={() => {
                            if (window.confirm(`¿Eliminar etapa "${s.nombre}"?`)) {
                              deleteStageMut.mutate(s.id);
                            }
                          }}
                        >
                          <Trash2 size={14} />
                        </IconButton>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Box>
        )}

        {/* TAB 2: TIPOS DE ACTIVIDAD */}
        {tab === 2 && (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <Box
              component="form"
              onSubmit={actTypeForm.handleSubmit((v) => saveActTypeMut.mutate(v))}
              sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}
            >
              <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1.5 }}>
                {editingActType
                  ? `Editando tipo: ${editingActType.nombre}`
                  : "Nuevo Tipo de Actividad"}
              </Typography>
              <Grid container spacing={1.5}>
                <Grid size={{ xs: 12, sm: 5 }}>
                  <Controller
                    name="nombre"
                    control={actTypeForm.control}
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
                </Grid>
                <Grid size={{ xs: 6, sm: 3 }}>
                  <Controller
                    name="color"
                    control={actTypeForm.control}
                    render={({ field }) => (
                      <TextField {...field} label="Color Hex" size="small" fullWidth />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 6, sm: 2 }}>
                  <Controller
                    name="dias_defecto"
                    control={actTypeForm.control}
                    render={({ field }) => (
                      <TextField
                        label="Días defecto"
                        type="number"
                        size="small"
                        fullWidth
                        value={field.value}
                        onChange={(e) => field.onChange(Number(e.target.value) || 0)}
                      />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 12, sm: 2 }} sx={{ display: "flex", alignItems: "center" }}>
                  <Controller
                    name="activo"
                    control={actTypeForm.control}
                    render={({ field }) => (
                      <FormControlLabel
                        control={
                          <Checkbox
                            size="small"
                            checked={field.value}
                            onChange={(e) => field.onChange(e.target.checked)}
                          />
                        }
                        label="Activo"
                      />
                    )}
                  />
                </Grid>
              </Grid>
              <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 1, mt: 1 }}>
                {editingActType && (
                  <Button size="small" onClick={() => startEditActType(null)}>
                    Cancelar
                  </Button>
                )}
                <Button
                  type="submit"
                  size="small"
                  variant="contained"
                  disabled={saveActTypeMut.isPending}
                >
                  {editingActType ? "Actualizar tipo" : "Crear tipo"}
                </Button>
              </Box>
            </Box>

            <Divider />

            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Tipo</TableCell>
                  <TableCell>Días defecto</TableCell>
                  <TableCell>Estado</TableCell>
                  <TableCell align="right">Acciones</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {activityTypes.map((t) => (
                  <TableRow key={t.id}>
                    <TableCell>
                      <Chip
                        size="small"
                        label={t.nombre}
                        variant="outlined"
                        sx={{ borderColor: t.color || undefined }}
                      />
                    </TableCell>
                    <TableCell>+{t.dias_defecto ?? 1} días</TableCell>
                    <TableCell>{t.activo !== false ? "Activo" : "Inactivo"}</TableCell>
                    <TableCell align="right">
                      <IconButton size="small" onClick={() => startEditActType(t)}>
                        <Edit2 size={14} />
                      </IconButton>
                      {canDelete && (
                        <IconButton
                          size="small"
                          color="error"
                          onClick={() => {
                            if (window.confirm(`¿Eliminar tipo "${t.nombre}"?`)) {
                              deleteActTypeMut.mutate(t.id);
                            }
                          }}
                        >
                          <Trash2 size={14} />
                        </IconButton>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Box>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cerrar</Button>
      </DialogActions>
    </Dialog>
  );
}
