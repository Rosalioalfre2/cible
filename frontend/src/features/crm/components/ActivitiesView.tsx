"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Card,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  IconButton,
  InputLabel,
  MenuItem,
  Pagination,
  Select,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { CalendarClock, CheckCircle2, Eye, XCircle } from "lucide-react";
import { formatDate } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import { cancelActivity, completeActivity, listGlobalActivities } from "../api";
import type { ActivityFilters, CaseActivity } from "../types";
import { SemaphoreChip } from "./SemaphoreChip";

interface ActivitiesViewProps {
  tablero?: number | "";
  asignadoA?: string;
  canEdit: boolean;
  onSelectCase: (caseId: number) => void;
}

export function ActivitiesView({
  tablero,
  asignadoA,
  canEdit,
  onSelectCase,
}: ActivitiesViewProps) {
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<ActivityFilters>({
    page: 1,
    page_size: 25,
    estado: "pendiente",
    semaforo: "",
  });

  const [completeTarget, setCompleteTarget] = useState<CaseActivity | null>(null);
  const [resultadoText, setResultadoText] = useState("");

  const effectiveFilters: ActivityFilters = {
    ...filters,
    tablero,
    asignado_a: asignadoA && asignadoA !== "sin_asignar" ? asignadoA : undefined,
  };

  const query = useQuery({
    queryKey: ["crm", "activities-global", effectiveFilters],
    queryFn: () => listGlobalActivities(effectiveFilters),
  });

  const completeMutation = useMutation({
    mutationFn: () => {
      if (!completeTarget) throw new Error("Sin actividad");
      return completeActivity(completeTarget.id, resultadoText);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm"] });
      notifySuccess("Actividad marcada como completada.");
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

  const rows = query.data?.results ?? [];
  const totalPages = query.data?.total_pages ?? 1;

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
      <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center" }}>
        <FormControl size="small" sx={{ minWidth: 160 }}>
          <InputLabel>Estado</InputLabel>
          <Select
            label="Estado"
            value={filters.estado ?? ""}
            onChange={(e) =>
              setFilters((f) => ({
                ...f,
                estado: e.target.value as ActivityFilters["estado"],
                page: 1,
              }))
            }
          >
            <MenuItem value="">Todos</MenuItem>
            <MenuItem value="pendiente">Pendientes</MenuItem>
            <MenuItem value="completada">Completadas</MenuItem>
            <MenuItem value="cancelada">Canceladas</MenuItem>
          </Select>
        </FormControl>

        <FormControl size="small" sx={{ minWidth: 160 }}>
          <InputLabel>Semáforo</InputLabel>
          <Select
            label="Semáforo"
            value={filters.semaforo ?? ""}
            onChange={(e) =>
              setFilters((f) => ({
                ...f,
                semaforo: e.target.value as ActivityFilters["semaforo"],
                page: 1,
              }))
            }
          >
            <MenuItem value="">Todos</MenuItem>
            <MenuItem value="vencida">Vencidas (Rojo)</MenuItem>
            <MenuItem value="hoy">Para hoy (Ámbar)</MenuItem>
            <MenuItem value="futura">Programadas (Verde)</MenuItem>
          </Select>
        </FormControl>
      </Box>

      {query.isError && (
        <Alert severity="error">No se pudieron cargar las próximas actividades.</Alert>
      )}

      <Card variant="outlined">
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Semáforo</TableCell>
                <TableCell>Tipo y Resumen</TableCell>
                <TableCell>Caso</TableCell>
                <TableCell>Vencimiento</TableCell>
                <TableCell>Responsable</TableCell>
                <TableCell>Estado</TableCell>
                <TableCell align="right">Acciones</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {query.isLoading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={7}>
                      <Skeleton height={36} />
                    </TableCell>
                  </TableRow>
                ))
              ) : rows.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={7} align="center" sx={{ py: 5 }}>
                    <CalendarClock size={28} style={{ opacity: 0.4, marginBottom: 6 }} />
                    <Typography variant="body2" color="text.secondary">
                      No hay actividades con los filtros seleccionados.
                    </Typography>
                  </TableCell>
                </TableRow>
              ) : (
                rows.map((act) => (
                  <TableRow key={act.id} hover>
                    <TableCell>
                      <SemaphoreChip semaforo={act.semaforo} />
                    </TableCell>
                    <TableCell>
                      <Chip
                        size="small"
                        label={act.tipo_nombre}
                        variant="outlined"
                        sx={{
                          mr: 1,
                          height: 20,
                          fontSize: 10.5,
                          borderColor: act.tipo_color || undefined,
                        }}
                      />
                      <Typography variant="body2" component="span" sx={{ fontWeight: 650 }}>
                        {act.resumen}
                      </Typography>
                      {act.resultado && (
                        <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                          Resultado: {act.resultado}
                        </Typography>
                      )}
                    </TableCell>
                    <TableCell>
                      <Button
                        size="small"
                        onClick={() => onSelectCase(act.caso)}
                        sx={{ p: 0, textTransform: "none", justifyContent: "flex-start" }}
                      >
                        {act.caso_codigo} · {act.caso_titulo}
                      </Button>
                    </TableCell>
                    <TableCell>
                      {formatDate(act.fecha_vencimiento)}
                      {act.hora_vencimiento ? ` ${act.hora_vencimiento.slice(0, 5)}` : ""}
                    </TableCell>
                    <TableCell>{act.asignado_a_nombre || "—"}</TableCell>
                    <TableCell>
                      <Chip
                        size="small"
                        label={act.estado}
                        color={
                          act.estado === "completada"
                            ? "success"
                            : act.estado === "cancelada"
                              ? "default"
                              : "info"
                        }
                        variant="outlined"
                      />
                    </TableCell>
                    <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
                      <Tooltip title="Ver caso">
                        <IconButton size="small" onClick={() => onSelectCase(act.caso)}>
                          <Eye size={15} />
                        </IconButton>
                      </Tooltip>
                      {canEdit && act.estado === "pendiente" && (
                        <>
                          <Tooltip title="Completar">
                            <IconButton
                              size="small"
                              color="success"
                              onClick={() => {
                                setCompleteTarget(act);
                                setResultadoText("");
                              }}
                            >
                              <CheckCircle2 size={15} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title="Cancelar">
                            <IconButton
                              size="small"
                              color="error"
                              onClick={() => {
                                if (window.confirm("¿Cancelar esta actividad pendiente?")) {
                                  cancelMutation.mutate(act.id);
                                }
                              }}
                            >
                              <XCircle size={15} />
                            </IconButton>
                          </Tooltip>
                        </>
                      )}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Card>

      {totalPages > 1 && (
        <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
          <Pagination
            count={totalPages}
            page={filters.page ?? 1}
            onChange={(_, p) => setFilters((f) => ({ ...f, page: p }))}
            color="primary"
          />
        </Box>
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
            label="Resultado / Acuerdos"
            multiline
            minRows={3}
            fullWidth
            value={resultadoText}
            onChange={(e) => setResultadoText(e.target.value)}
            placeholder="Describe el resultado de la gestión..."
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
            {completeMutation.isPending ? "Guardando..." : "Marcar completada"}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
