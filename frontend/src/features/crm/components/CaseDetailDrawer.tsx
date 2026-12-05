"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import dayjs from "dayjs";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Autocomplete,
  Box,
  Button,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Drawer,
  FormControl,
  FormControlLabel,
  FormHelperText,
  Grid,
  IconButton,
  InputLabel,
  MenuItem,
  Select,
  Skeleton,
  Tab,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  ArrowRightLeft,
  CalendarClock,
  CheckCircle2,
  Edit2,
  ExternalLink,
  History,
  MessageSquarePlus,
  Send,
  Trash2,
  X,
  XCircle,
} from "lucide-react";
import { displayDateToIso, isValidDisplayDate } from "@/features/contacts/dateUtils";
import type { UserOption } from "@/features/contacts/types";
import { formatDate, formatDateTime } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import {
  cancelActivity,
  completeActivity,
  createCaseActivity,
  createCaseNote,
  deleteCase,
  getCase,
  getCaseChatter,
  listCaseActivities,
  listCaseDerivations,
  moveCaseStage,
} from "../api";
import { NOTE_TIPO_LABELS, PRIORIDAD_META } from "../constants";
import type {
  ActivityType,
  Board,
  Case,
  CaseActivity,
  CaseNoteTipo,
  ChatterCategory,
  DepartmentOption,
} from "../types";
import { DeriveCaseDialog } from "./DeriveCaseDialog";
import { SemaphoreChip } from "./SemaphoreChip";

const noteSchema = z.object({
  tipo: z.enum(["nota", "llamada", "mensaje", "sistema"]),
  cuerpo: z.string().trim().min(1, "Escribe el contenido de la nota."),
  es_interna: z.boolean(),
  menciones_ids: z.array(z.number()),
});
type NoteFormValues = z.infer<typeof noteSchema>;

const activitySchema = z.object({
  tipo: z.number().min(1, "Selecciona un tipo de actividad."),
  resumen: z.string().trim().min(1, "El resumen es obligatorio."),
  nota: z.string(),
  fecha_vencimiento: z
    .string()
    .trim()
    .min(1, "La fecha es obligatoria.")
    .refine((v) => isValidDisplayDate(v), "Formato inválido. Usa dd/mm/yyyy."),
  hora_vencimiento: z.string(),
  asignado_a: z.number().nullable(),
});
type ActivityFormValues = z.infer<typeof activitySchema>;

interface CaseDetailDrawerProps {
  caseId: number | null;
  onClose: () => void;
  boards: Board[];
  activityTypes: ActivityType[];
  departments: DepartmentOption[];
  users: UserOption[];
  canEdit: boolean;
  canDelete: boolean;
  onEditCase: (c: Case) => void;
}

export function CaseDetailDrawer({
  caseId,
  onClose,
  boards,
  activityTypes,
  departments,
  users,
  canEdit,
  canDelete,
  onEditCase,
}: CaseDetailDrawerProps) {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState(0);
  const [chatterCat, setChatterCat] = useState<ChatterCategory>("todo");
  const [deriveOpen, setDeriveOpen] = useState(false);
  const [completeTarget, setCompleteTarget] = useState<CaseActivity | null>(null);
  const [resultadoText, setResultadoText] = useState("");

  const caseQuery = useQuery({
    queryKey: ["crm", "case", caseId],
    queryFn: () => getCase(caseId!),
    enabled: Boolean(caseId),
  });

  const chatterQuery = useQuery({
    queryKey: ["crm", "chatter", caseId, chatterCat],
    queryFn: () => getCaseChatter(caseId!, chatterCat),
    enabled: Boolean(caseId) && tab === 0,
  });

  const activitiesQuery = useQuery({
    queryKey: ["crm", "case-activities", caseId],
    queryFn: () => listCaseActivities(caseId!),
    enabled: Boolean(caseId) && tab === 1,
  });

  const derivationsQuery = useQuery({
    queryKey: ["crm", "case-derivations", caseId],
    queryFn: () => listCaseDerivations(caseId!),
    enabled: Boolean(caseId) && tab === 2,
  });

  const noteForm = useForm<NoteFormValues>({
    resolver: zodResolver(noteSchema),
    defaultValues: { tipo: "nota", cuerpo: "", es_interna: true, menciones_ids: [] },
  });

  const activityForm = useForm<ActivityFormValues>({
    resolver: zodResolver(activitySchema),
    defaultValues: {
      tipo: 0,
      resumen: "",
      nota: "",
      fecha_vencimiento: dayjs().add(1, "day").format("DD/MM/YYYY"),
      hora_vencimiento: "",
      asignado_a: null,
    },
  });

  useEffect(() => {
    if (!caseId) return;
    setTab(0);
    setChatterCat("todo");
    const defaultType = activityTypes.find((t) => t.activo !== false);
    const days = defaultType?.dias_defecto ?? 1;
    activityForm.reset({
      tipo: defaultType?.id ?? 0,
      resumen: "",
      nota: "",
      fecha_vencimiento: dayjs().add(days, "day").format("DD/MM/YYYY"),
      hora_vencimiento: "",
      asignado_a: caseQuery.data?.asignado_a ?? null,
    });
  }, [caseId, activityTypes]); // eslint-disable-line react-hooks/exhaustive-deps

  const moveStageMutation = useMutation({
    mutationFn: (etapaId: number) => moveCaseStage(caseId!, { etapa_id: etapaId }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess("Etapa actualizada.");
    },
    onError: (err) => notifyError(err, "No se pudo mover la etapa."),
  });

  const addNoteMutation = useMutation({
    mutationFn: (v: NoteFormValues) => createCaseNote(caseId!, v),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "chatter", caseId] });
      noteForm.reset({ tipo: "nota", cuerpo: "", es_interna: true, menciones_ids: [] });
      notifySuccess("Nota agregada al Chatter.");
    },
    onError: (err) => notifyError(err, "No se pudo agregar la nota."),
  });

  const addActivityMutation = useMutation({
    mutationFn: (v: ActivityFormValues) => {
      const isoDate = displayDateToIso(v.fecha_vencimiento);
      if (!isoDate) throw { detail: "Fecha inválida. Usa dd/mm/yyyy." };
      return createCaseActivity(caseId!, {
        tipo: v.tipo,
        resumen: v.resumen,
        nota: v.nota,
        fecha_vencimiento: isoDate,
        hora_vencimiento: v.hora_vencimiento.trim() || null,
        asignado_a: v.asignado_a,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      const defaultType = activityTypes.find((t) => t.activo !== false);
      const days = defaultType?.dias_defecto ?? 1;
      activityForm.reset({
        tipo: defaultType?.id ?? 0,
        resumen: "",
        nota: "",
        fecha_vencimiento: dayjs().add(days, "day").format("DD/MM/YYYY"),
        hora_vencimiento: "",
        asignado_a: caseQuery.data?.asignado_a ?? null,
      });
      notifySuccess("Próxima actividad agendada.");
    },
    onError: (err) => notifyError(err, "No se pudo agendar la actividad."),
  });

  const completeMutation = useMutation({
    mutationFn: () => completeActivity(completeTarget!.id, resultadoText),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess("Actividad completada.");
      setCompleteTarget(null);
      setResultadoText("");
    },
    onError: (err) => notifyError(err, "No se pudo completar la actividad."),
  });

  const cancelMutation = useMutation({
    mutationFn: (id: number) => cancelActivity(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess("Actividad cancelada.");
    },
    onError: (err) => notifyError(err, "No se pudo cancelar la actividad."),
  });

  const deleteCaseMutation = useMutation({
    mutationFn: () => deleteCase(caseId!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess("Caso eliminado.");
      onClose();
    },
    onError: (err) => notifyError(err, "No se pudo eliminar el caso."),
  });

  const c = caseQuery.data;
  const boardStages =
    boards
      .find((b) => b.id === c?.tablero)
      ?.etapas.filter((s) => s.activo !== false) ?? [];

  return (
    <>
      <Drawer
        anchor="right"
        open={Boolean(caseId)}
        onClose={onClose}
        slotProps={{ paper: { sx: { width: { xs: "100%", sm: 620, md: 680 } } } }}
      >
        {caseQuery.isLoading || !c ? (
          <Box sx={{ p: 3, display: "flex", flexDirection: "column", gap: 2 }}>
            <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <Skeleton width={200} height={32} />
              <IconButton onClick={onClose}>
                <X size={18} />
              </IconButton>
            </Box>
            {caseQuery.isError ? (
              <Alert severity="error">No se pudo cargar el detalle del caso.</Alert>
            ) : (
              <>
                <Skeleton variant="rounded" height={90} />
                <Skeleton variant="rounded" height={340} />
              </>
            )}
          </Box>
        ) : (
          <Box sx={{ display: "flex", flexDirection: "column", height: "100%" }}>
            {/* Header */}
            <Box sx={{ p: 2.5, borderBottom: 1, borderColor: "divider" }}>
              <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 1 }}>
                <Box>
                  <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
                    <Chip size="small" label={c.codigo} sx={{ fontWeight: 750 }} />
                    <Chip
                      size="small"
                      color={PRIORIDAD_META[c.prioridad ?? "media"].color}
                      label={PRIORIDAD_META[c.prioridad ?? "media"].label}
                    />
                    <SemaphoreChip
                      semaforo={c.semaforo_actividad}
                      proximaActividad={c.proxima_actividad}
                    />
                    {c.cerrado_en && <Chip size="small" color="success" label="Cerrado" />}
                  </Box>
                  <Typography variant="h6" sx={{ fontWeight: 800, mt: 1 }}>
                    {c.titulo}
                  </Typography>
                </Box>
                <IconButton onClick={onClose} size="small">
                  <X size={18} />
                </IconButton>
              </Box>

              {/* Quick actions & stage switcher */}
              <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center", mt: 1.5 }}>
                {canEdit && boardStages.length > 0 && (
                  <FormControl size="small" sx={{ minWidth: 190 }}>
                    <InputLabel>Etapa</InputLabel>
                    <Select
                      label="Etapa"
                      value={c.etapa}
                      disabled={moveStageMutation.isPending}
                      onChange={(e) => moveStageMutation.mutate(Number(e.target.value))}
                    >
                      {boardStages.map((s) => (
                        <MenuItem key={s.id} value={s.id}>
                          {s.nombre}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                )}
                {canEdit && (
                  <>
                    <Button
                      size="small"
                      variant="outlined"
                      startIcon={<ArrowRightLeft size={14} />}
                      onClick={() => setDeriveOpen(true)}
                    >
                      Derivar área
                    </Button>
                    <Button
                      size="small"
                      variant="outlined"
                      startIcon={<Edit2 size={14} />}
                      onClick={() => onEditCase(c)}
                    >
                      Editar
                    </Button>
                  </>
                )}
                {canDelete && (
                  <Tooltip title="Eliminar caso">
                    <IconButton
                      size="small"
                      color="error"
                      onClick={() => {
                        if (window.confirm(`¿Eliminar el caso ${c.codigo}?`)) {
                          deleteCaseMutation.mutate();
                        }
                      }}
                    >
                      <Trash2 size={16} />
                    </IconButton>
                  </Tooltip>
                )}
              </Box>

              {/* Metadata */}
              <Box sx={{ mt: 1.5, display: "flex", flexWrap: "wrap", gap: 2, fontSize: 13 }}>
                <Box>
                  <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                    Contacto
                  </Typography>
                  <Button
                    component={Link}
                    href={`/contactos/${c.contacto}`}
                    size="small"
                    endIcon={<ExternalLink size={12} />}
                    sx={{ p: 0, minWidth: 0, textTransform: "none", fontWeight: 700 }}
                  >
                    {c.contacto_nombre}
                  </Button>
                </Box>
                <Box>
                  <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                    Área / Responsable
                  </Typography>
                  <Typography variant="body2" sx={{ fontWeight: 600 }}>
                    {[c.departamento_nombre || "Sin área", c.asignado_a_nombre || "Sin asignar"].join(
                      " · ",
                    )}
                  </Typography>
                </Box>
                {c.fecha_limite && (
                  <Box>
                    <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                      Fecha límite
                    </Typography>
                    <Typography variant="body2" sx={{ fontWeight: 600 }}>
                      {formatDateTime(c.fecha_limite)}
                    </Typography>
                  </Box>
                )}
              </Box>

              {c.descripcion && (
                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ mt: 1.25, whiteSpace: "pre-wrap" }}
                >
                  {c.descripcion}
                </Typography>
              )}
            </Box>

            <Tabs
              value={tab}
              onChange={(_, v) => setTab(v)}
              sx={{ borderBottom: 1, borderColor: "divider", px: 2 }}
            >
              <Tab label="Chatter" />
              <Tab label="Próximas Actividades" />
              <Tab label="Derivaciones" />
            </Tabs>

            <Box sx={{ flex: 1, overflowY: "auto", p: 2.5 }}>
              {/* TAB 0: CHATTER UNIFICADO */}
              {tab === 0 && (
                <Box sx={{ display: "flex", flexDirection: "column", gap: 2.5 }}>
                  {canEdit && (
                    <Box
                      component="form"
                      onSubmit={noteForm.handleSubmit((v) => addNoteMutation.mutate(v))}
                      sx={{
                        p: 1.75,
                        border: 1,
                        borderColor: "divider",
                        borderRadius: 2,
                        display: "flex",
                        flexDirection: "column",
                        gap: 1.5,
                      }}
                    >
                      <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center" }}>
                        <Controller
                          name="tipo"
                          control={noteForm.control}
                          render={({ field }) => (
                            <FormControl size="small" sx={{ minWidth: 170 }}>
                              <InputLabel>Tipo</InputLabel>
                              <Select
                                label="Tipo"
                                value={field.value}
                                onChange={(e) => field.onChange(e.target.value as CaseNoteTipo)}
                              >
                                <MenuItem value="nota">{NOTE_TIPO_LABELS.nota}</MenuItem>
                                <MenuItem value="llamada">{NOTE_TIPO_LABELS.llamada}</MenuItem>
                                <MenuItem value="mensaje">{NOTE_TIPO_LABELS.mensaje}</MenuItem>
                              </Select>
                            </FormControl>
                          )}
                        />
                        <Controller
                          name="es_interna"
                          control={noteForm.control}
                          render={({ field }) => (
                            <FormControlLabel
                              control={
                                <Checkbox
                                  size="small"
                                  checked={field.value}
                                  onChange={(e) => field.onChange(e.target.checked)}
                                />
                              }
                              label="Nota interna"
                            />
                          )}
                        />
                      </Box>

                      <Controller
                        name="cuerpo"
                        control={noteForm.control}
                        render={({ field, fieldState }) => (
                          <TextField
                            {...field}
                            size="small"
                            multiline
                            minRows={2}
                            placeholder="Escribe una nota, resumen de llamada o seguimiento..."
                            error={Boolean(fieldState.error)}
                            helperText={fieldState.error?.message}
                          />
                        )}
                      />

                      <Controller
                        name="menciones_ids"
                        control={noteForm.control}
                        render={({ field }) => (
                          <Autocomplete
                            multiple
                            size="small"
                            options={users}
                            getOptionLabel={(u) => u.nombre_completo || u.email}
                            value={users.filter((u) => field.value.includes(u.id))}
                            onChange={(_, sel) => field.onChange(sel.map((x) => x.id))}
                            renderInput={(params) => (
                              <TextField {...params} label="@Mencionar compañeros" />
                            )}
                          />
                        )}
                      />

                      <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
                        <Button
                          type="submit"
                          size="small"
                          variant="contained"
                          startIcon={<Send size={14} />}
                          disabled={addNoteMutation.isPending}
                        >
                          {addNoteMutation.isPending ? "Publicando..." : "Publicar en Chatter"}
                        </Button>
                      </Box>
                    </Box>
                  )}

                  <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
                    {(
                      [
                        { id: "todo", label: "Todo" },
                        { id: "nota", label: "Notas" },
                        { id: "actividad", label: "Actividades" },
                        { id: "derivacion", label: "Derivaciones" },
                        { id: "cambio", label: "Cambios" },
                      ] as const
                    ).map((cat) => (
                      <Chip
                        key={cat.id}
                        size="small"
                        label={cat.label}
                        color={chatterCat === cat.id ? "primary" : "default"}
                        variant={chatterCat === cat.id ? "filled" : "outlined"}
                        onClick={() => setChatterCat(cat.id)}
                      />
                    ))}
                  </Box>

                  {chatterQuery.isLoading ? (
                    <Skeleton variant="rounded" height={220} />
                  ) : (chatterQuery.data ?? []).length === 0 ? (
                    <Typography variant="body2" color="text.secondary" sx={{ textAlign: "center", py: 3 }}>
                      Sin eventos en el Chatter para este filtro.
                    </Typography>
                  ) : (
                    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
                      {(chatterQuery.data ?? []).map((item) => {
                        const Icon =
                          item.categoria === "nota"
                            ? MessageSquarePlus
                            : item.categoria === "actividad"
                              ? CalendarClock
                              : item.categoria === "derivacion"
                                ? ArrowRightLeft
                                : History;
                        const menciones = Array.isArray(item.detalle?.menciones)
                          ? (item.detalle.menciones as { id: number; nombre: string }[])
                          : [];

                        return (
                          <Box
                            key={item.id}
                            sx={{
                              p: 1.5,
                              border: 1,
                              borderColor: "divider",
                              borderRadius: 2,
                              display: "flex",
                              gap: 1.25,
                            }}
                          >
                            <Box sx={{ pt: 0.25, color: "primary.main" }}>
                              <Icon size={16} />
                            </Box>
                            <Box sx={{ flex: 1, minWidth: 0 }}>
                              <Box sx={{ display: "flex", justifyContent: "space-between", gap: 1, flexWrap: "wrap" }}>
                                <Typography variant="body2" sx={{ fontWeight: 700 }}>
                                  {item.titulo}
                                </Typography>
                                <Typography variant="caption" color="text.secondary">
                                  {formatDateTime(item.fecha)}
                                </Typography>
                              </Box>
                              <Typography variant="caption" color="text.secondary">
                                Por: {item.autor_nombre}
                              </Typography>
                              {item.descripcion && (
                                <Typography variant="body2" sx={{ mt: 0.75, whiteSpace: "pre-wrap" }}>
                                  {item.descripcion}
                                </Typography>
                              )}
                              {menciones.length > 0 && (
                                <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap", mt: 0.75 }}>
                                  {menciones.map((m) => (
                                    <Chip key={m.id} size="small" label={`@${m.nombre}`} variant="outlined" />
                                  ))}
                                </Box>
                              )}
                            </Box>
                          </Box>
                        );
                      })}
                    </Box>
                  )}
                </Box>
              )}

              {/* TAB 1: PRÓXIMAS ACTIVIDADES DEL CASO */}
              {tab === 1 && (
                <Box sx={{ display: "flex", flexDirection: "column", gap: 2.5 }}>
                  {canEdit && (
                    <Box
                      component="form"
                      onSubmit={activityForm.handleSubmit((v) => addActivityMutation.mutate(v))}
                      sx={{
                        p: 1.75,
                        border: 1,
                        borderColor: "divider",
                        borderRadius: 2,
                        display: "flex",
                        flexDirection: "column",
                        gap: 1.5,
                      }}
                    >
                      <Typography variant="subtitle2" sx={{ fontWeight: 750 }}>
                        Planificar Próxima Actividad
                      </Typography>
                      <Grid container spacing={1.5}>
                        <Grid size={{ xs: 12, sm: 6 }}>
                          <Controller
                            name="tipo"
                            control={activityForm.control}
                            render={({ field, fieldState }) => (
                              <FormControl fullWidth size="small" error={Boolean(fieldState.error)}>
                                <InputLabel>Tipo *</InputLabel>
                                <Select
                                  label="Tipo *"
                                  value={field.value || ""}
                                  onChange={(e) => {
                                    const typeId = Number(e.target.value);
                                    field.onChange(typeId);
                                    const tObj = activityTypes.find((x) => x.id === typeId);
                                    if (tObj?.dias_defecto !== undefined) {
                                      activityForm.setValue(
                                        "fecha_vencimiento",
                                        dayjs().add(tObj.dias_defecto, "day").format("DD/MM/YYYY"),
                                      );
                                    }
                                  }}
                                >
                                  {activityTypes
                                    .filter((t) => t.activo !== false)
                                    .map((t) => (
                                      <MenuItem key={t.id} value={t.id}>
                                        {t.nombre}
                                      </MenuItem>
                                    ))}
                                </Select>
                                {fieldState.error && (
                                  <FormHelperText>{fieldState.error.message}</FormHelperText>
                                )}
                              </FormControl>
                            )}
                          />
                        </Grid>

                        <Grid size={{ xs: 12, sm: 6 }}>
                          <Controller
                            name="asignado_a"
                            control={activityForm.control}
                            render={({ field }) => (
                              <Autocomplete
                                size="small"
                                options={users}
                                getOptionLabel={(u) => u.nombre_completo || u.email}
                                value={users.find((u) => u.id === field.value) ?? null}
                                onChange={(_, val) => field.onChange(val ? val.id : null)}
                                renderInput={(params) => (
                                  <TextField {...params} label="Responsable" />
                                )}
                              />
                            )}
                          />
                        </Grid>

                        <Grid size={{ xs: 12 }}>
                          <Controller
                            name="resumen"
                            control={activityForm.control}
                            render={({ field, fieldState }) => (
                              <TextField
                                {...field}
                                label="Resumen *"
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
                            name="fecha_vencimiento"
                            control={activityForm.control}
                            render={({ field, fieldState }) => (
                              <TextField
                                {...field}
                                label="Fecha vencimiento (dd/mm/yyyy) *"
                                placeholder="dd/mm/yyyy"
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
                            name="hora_vencimiento"
                            control={activityForm.control}
                            render={({ field }) => (
                              <TextField
                                {...field}
                                label="Hora (HH:mm opcional)"
                                placeholder="10:30"
                                size="small"
                                fullWidth
                              />
                            )}
                          />
                        </Grid>

                        <Grid size={{ xs: 12 }}>
                          <Controller
                            name="nota"
                            control={activityForm.control}
                            render={({ field }) => (
                              <TextField
                                {...field}
                                label="Detalle / nota"
                                size="small"
                                multiline
                                minRows={2}
                                fullWidth
                              />
                            )}
                          />
                        </Grid>
                      </Grid>
                      <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
                        <Button
                          type="submit"
                          size="small"
                          variant="contained"
                          disabled={addActivityMutation.isPending}
                        >
                          {addActivityMutation.isPending ? "Agendando..." : "Agendar actividad"}
                        </Button>
                      </Box>
                    </Box>
                  )}

                  <Divider />

                  {activitiesQuery.isLoading ? (
                    <Skeleton variant="rounded" height={180} />
                  ) : (activitiesQuery.data ?? []).length === 0 ? (
                    <Typography variant="body2" color="text.secondary" sx={{ textAlign: "center", py: 3 }}>
                      No hay actividades registradas para este caso.
                    </Typography>
                  ) : (
                    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
                      {(activitiesQuery.data ?? []).map((act) => (
                        <Box
                          key={act.id}
                          sx={{
                            p: 1.5,
                            border: 1,
                            borderColor: "divider",
                            borderRadius: 2,
                            display: "flex",
                            justifyContent: "space-between",
                            gap: 1.5,
                            alignItems: "flex-start",
                          }}
                        >
                          <Box sx={{ flex: 1 }}>
                            <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
                              <SemaphoreChip semaforo={act.semaforo} />
                              <Chip size="small" label={act.tipo_nombre} variant="outlined" />
                              <Typography variant="body2" sx={{ fontWeight: 700 }}>
                                {act.resumen}
                              </Typography>
                            </Box>
                            <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 0.5 }}>
                              Vence: {formatDate(act.fecha_vencimiento)}
                              {act.hora_vencimiento ? ` ${act.hora_vencimiento.slice(0, 5)}` : ""}
                              {act.asignado_a_nombre ? ` · ${act.asignado_a_nombre}` : ""}
                            </Typography>
                            {act.nota && (
                              <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
                                {act.nota}
                              </Typography>
                            )}
                            {act.resultado && (
                              <Typography variant="body2" color="success.main" sx={{ mt: 0.5 }}>
                                Resultado: {act.resultado}
                              </Typography>
                            )}
                          </Box>
                          {canEdit && act.estado === "pendiente" && (
                            <Box sx={{ display: "flex", gap: 0.5 }}>
                              <Tooltip title="Completar">
                                <IconButton
                                  size="small"
                                  color="success"
                                  onClick={() => {
                                    setCompleteTarget(act);
                                    setResultadoText("");
                                  }}
                                >
                                  <CheckCircle2 size={16} />
                                </IconButton>
                              </Tooltip>
                              <Tooltip title="Cancelar">
                                <IconButton
                                  size="small"
                                  color="error"
                                  onClick={() => {
                                    if (window.confirm("¿Cancelar esta actividad?")) {
                                      cancelMutation.mutate(act.id);
                                    }
                                  }}
                                >
                                  <XCircle size={16} />
                                </IconButton>
                              </Tooltip>
                            </Box>
                          )}
                        </Box>
                      ))}
                    </Box>
                  )}
                </Box>
              )}

              {/* TAB 2: DERIVACIONES */}
              {tab === 2 && (
                <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
                  <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <Typography variant="subtitle2" sx={{ fontWeight: 750 }}>
                      Historial de derivaciones entre áreas
                    </Typography>
                    {canEdit && (
                      <Button
                        size="small"
                        variant="outlined"
                        startIcon={<ArrowRightLeft size={14} />}
                        onClick={() => setDeriveOpen(true)}
                      >
                        Nueva derivación
                      </Button>
                    )}
                  </Box>
                  {derivationsQuery.isLoading ? (
                    <Skeleton variant="rounded" height={160} />
                  ) : (derivationsQuery.data ?? []).length === 0 ? (
                    <Typography variant="body2" color="text.secondary" sx={{ textAlign: "center", py: 3 }}>
                      Este caso aún no ha sido derivado entre áreas.
                    </Typography>
                  ) : (
                    (derivationsQuery.data ?? []).map((d) => (
                      <Box
                        key={d.id}
                        sx={{ p: 1.5, border: 1, borderColor: "divider", borderRadius: 2 }}
                      >
                        <Box sx={{ display: "flex", justifyContent: "space-between", gap: 1 }}>
                          <Typography variant="body2" sx={{ fontWeight: 700 }}>
                            {d.departamento_origen_nombre || "Sin área"} →{" "}
                            {d.departamento_destino_nombre}
                          </Typography>
                          <Typography variant="caption" color="text.secondary">
                            {formatDateTime(d.creado_en)}
                          </Typography>
                        </Box>
                        <Typography variant="caption" color="text.secondary">
                          Derivado por: {d.derivado_por_nombre || "Sistema"}
                          {d.usuario_destino_nombre
                            ? ` · Asignado a: ${d.usuario_destino_nombre}`
                            : ""}
                        </Typography>
                        <Typography variant="body2" sx={{ mt: 0.75 }}>
                          {d.motivo}
                        </Typography>
                      </Box>
                    ))
                  )}
                </Box>
              )}
            </Box>
          </Box>
        )}
      </Drawer>

      {c && (
        <DeriveCaseDialog
          open={deriveOpen}
          onClose={() => setDeriveOpen(false)}
          caseItem={c}
          departments={departments}
          users={users}
        />
      )}

      <Dialog
        open={Boolean(completeTarget)}
        onClose={() => setCompleteTarget(null)}
        fullWidth
        maxWidth="xs"
      >
        <DialogTitle sx={{ fontWeight: 750 }}>Completar Actividad</DialogTitle>
        <DialogContent dividers>
          <Typography variant="body2" sx={{ mb: 1.5 }}>
            <strong>{completeTarget?.tipo_nombre}:</strong> {completeTarget?.resumen}
          </Typography>
          <TextField
            label="Resultado / observación"
            multiline
            minRows={3}
            fullWidth
            value={resultadoText}
            onChange={(e) => setResultadoText(e.target.value)}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setCompleteTarget(null)}>Cancelar</Button>
          <Button
            variant="contained"
            color="success"
            disabled={completeMutation.isPending}
            onClick={() => completeMutation.mutate()}
          >
            Completar
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
