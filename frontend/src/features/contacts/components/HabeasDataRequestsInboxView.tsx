"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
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
  Menu,
  MenuItem,
  Pagination,
  Paper,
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
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  Eye,
  FileLock2,
  Play,
  Plus,
  Search,
  XCircle,
} from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { parseApiError } from "@/utils/apiError";
import { formatDate, formatDateTime } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import {
  approveHabeasRequest,
  cancelHabeasRequest,
  downloadHabeasRequestExport,
  executeHabeasRequest,
  getHabeasRequestsSummary,
  listHabeasRequests,
  rejectHabeasRequest,
} from "../api";
import {
  HABEAS_REQUEST_ESTADO_META,
  HABEAS_REQUEST_TIPO_META,
  HABEAS_SEMAFORO_META,
} from "../constants";
import type { HabeasDataRequest, HabeasDataRequestFilters } from "../types";
import { HabeasDataRequestDialog } from "./HabeasDataRequestDialog";

type ActionMode = "aprobar" | "rechazar" | "cancelar" | null;

export function HabeasDataRequestsInboxView() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canManage = hasPermission(PERMISOS.contactos.habeasData.gestionar);

  const [filters, setFilters] = useState<HabeasDataRequestFilters>({
    page: 1,
    page_size: 25,
    search: "",
    tipo: "",
    estado: "",
    vencidas: false,
  });

  const [createOpen, setCreateOpen] = useState(false);
  const [detailTarget, setDetailTarget] = useState<HabeasDataRequest | null>(null);
  const [decisionTarget, setDecisionTarget] = useState<{
    req: HabeasDataRequest;
    mode: ActionMode;
  } | null>(null);
  const [decisionNota, setDecisionNota] = useState("");
  const [ejecutarAhora, setEjecutarAhora] = useState(false);
  const [executeTarget, setExecuteTarget] = useState<HabeasDataRequest | null>(null);
  const [downloadAnchor, setDownloadAnchor] = useState<{
    el: HTMLElement;
    req: HabeasDataRequest;
  } | null>(null);

  const listQuery = useQuery({
    queryKey: ["contacts", "habeas-requests", filters],
    queryFn: () => listHabeasRequests(filters),
  });

  const summaryQuery = useQuery({
    queryKey: ["contacts", "habeas-requests", "summary"],
    queryFn: () => getHabeasRequestsSummary(),
  });

  const decisionMutation = useMutation({
    mutationFn: async () => {
      if (!decisionTarget) throw new Error("Sin solicitud seleccionada.");
      const { req, mode } = decisionTarget;
      if (mode === "aprobar") {
        return approveHabeasRequest(req.id, {
          decision_nota: decisionNota,
          ejecutar_ahora: ejecutarAhora,
        });
      }
      if (mode === "rechazar") {
        return rejectHabeasRequest(req.id, { decision_nota: decisionNota });
      }
      return cancelHabeasRequest(req.id, { decision_nota: decisionNota, ejecutar_ahora: false });
    },
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess(`Solicitud ${updated.codigo} actualizada a '${updated.estado}'.`);
      setDecisionTarget(null);
      setDecisionNota("");
      setEjecutarAhora(false);
    },
    onError: (err) => notifyError(err, "No se pudo actualizar la solicitud."),
  });

  const executeMutation = useMutation({
    mutationFn: (req: HabeasDataRequest) => executeHabeasRequest(req.id, {}),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess(`Solicitud ${updated.codigo} ejecutada correctamente.`);
      setExecuteTarget(null);
    },
    onError: (err) => notifyError(err, "No se pudo ejecutar la solicitud."),
  });

  const handleDownload = async (req: HabeasDataRequest, formato: "json" | "csv") => {
    setDownloadAnchor(null);
    try {
      await downloadHabeasRequestExport(req.id, formato);
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess(`Exportación ${formato.toUpperCase()} generada para ${req.codigo}.`);
    } catch (err) {
      notifyError(err, "No se pudo descargar la exportación Habeas Data.");
    }
  };

  const rows = listQuery.data?.results ?? [];
  const totalPages = listQuery.data?.total_pages ?? 1;
  const summary = summaryQuery.data;

  return (
    <Box sx={{ maxWidth: 1360, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 2 }}>
        <Box>
          <Button
            component={Link}
            href="/contactos"
            startIcon={<ArrowLeft size={16} />}
            size="small"
            sx={{ mb: 0.5 }}
          >
            Directorio de contactos
          </Button>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.25 }}>
            <FileLock2 size={24} />
            <Box>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                Bandeja de Solicitudes Habeas Data (ARCO)
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Flujo auditable de exportación (JSON/CSV), anonimización y eliminación con aprobación,
                plazos y registro en bitácora de seguridad.
              </Typography>
            </Box>
          </Box>
        </Box>

        {canManage && (
          <Button
            variant="contained"
            size="small"
            startIcon={<Plus size={16} />}
            onClick={() => setCreateOpen(true)}
          >
            Nueva solicitud
          </Button>
        )}
      </Box>

      {/* KPIs de estado y plazos */}
      <Grid container spacing={2}>
        {summaryQuery.isLoading ? (
          Array.from({ length: 4 }).map((_, i) => (
            <Grid size={{ xs: 6, md: 3 }} key={i}>
              <Skeleton variant="rounded" height={86} />
            </Grid>
          ))
        ) : (
          [
            { label: "Pendientes de revisión", value: summary?.pendientes ?? 0, color: "warning.main" },
            { label: "Aprobadas por ejecutar", value: summary?.aprobadas ?? 0, color: "info.main" },
            {
              label: "Vencidas / Por vencer",
              value: `${summary?.vencidas ?? 0} / ${summary?.por_vencer ?? 0}`,
              color: (summary?.vencidas ?? 0) > 0 ? "error.main" : "text.primary",
            },
            { label: "Completadas", value: summary?.completadas ?? 0, color: "success.main" },
          ].map((kpi) => (
            <Grid size={{ xs: 6, md: 3 }} key={kpi.label}>
              <Card variant="outlined">
                <CardContent sx={{ py: 1.5 }}>
                  <Typography variant="h5" sx={{ fontWeight: 800, color: kpi.color }}>
                    {kpi.value}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    {kpi.label}
                  </Typography>
                </CardContent>
              </Card>
            </Grid>
          ))
        )}
      </Grid>

      {/* Filtros */}
      <Card variant="outlined" sx={{ p: 2 }}>
        <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "center" }}>
          <TextField
            size="small"
            placeholder="Buscar código, contacto, solicitante o motivo..."
            value={filters.search ?? ""}
            onChange={(e) => setFilters((f) => ({ ...f, search: e.target.value, page: 1 }))}
            sx={{ minWidth: 260, flex: 1 }}
            slotProps={{
              input: {
                startAdornment: <Search size={16} style={{ marginRight: 8, opacity: 0.6 }} />,
              },
            }}
          />

          <FormControl size="small" sx={{ minWidth: 165 }}>
            <InputLabel>Tipo</InputLabel>
            <Select
              label="Tipo"
              value={filters.tipo ?? ""}
              onChange={(e) => setFilters((f) => ({ ...f, tipo: e.target.value, page: 1 }))}
            >
              <MenuItem value="">Todos</MenuItem>
              {Object.entries(HABEAS_REQUEST_TIPO_META).map(([k, meta]) => (
                <MenuItem key={k} value={k}>
                  {meta.label}
                </MenuItem>
              ))}
            </Select>
          </FormControl>

          <FormControl size="small" sx={{ minWidth: 165 }}>
            <InputLabel>Estado</InputLabel>
            <Select
              label="Estado"
              value={filters.estado ?? ""}
              onChange={(e) => setFilters((f) => ({ ...f, estado: e.target.value, page: 1 }))}
            >
              <MenuItem value="">Todos</MenuItem>
              {Object.entries(HABEAS_REQUEST_ESTADO_META).map(([k, meta]) => (
                <MenuItem key={k} value={k}>
                  {meta.label}
                </MenuItem>
              ))}
            </Select>
          </FormControl>

          <FormControlLabel
            control={
              <Checkbox
                size="small"
                checked={Boolean(filters.vencidas)}
                onChange={(e) =>
                  setFilters((f) => ({ ...f, vencidas: e.target.checked, page: 1 }))
                }
              />
            }
            label="Solo vencidas"
          />
        </Box>
      </Card>

      {listQuery.isError && (
        <Alert severity="error">
          {parseApiError(listQuery.error, "No se pudieron cargar las solicitudes.").message}
        </Alert>
      )}

      {/* Tabla principal */}
      <TableContainer component={Paper} variant="outlined">
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Código</TableCell>
              <TableCell>Contacto</TableCell>
              <TableCell>Tipo</TableCell>
              <TableCell>Estado</TableCell>
              <TableCell>Plazo (dd/mm/yyyy)</TableCell>
              <TableCell>Creada</TableCell>
              <TableCell align="right">Acciones</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {listQuery.isLoading ? (
              Array.from({ length: 5 }).map((_, i) => (
                <TableRow key={i}>
                  <TableCell colSpan={7}>
                    <Skeleton height={34} />
                  </TableCell>
                </TableRow>
              ))
            ) : rows.length === 0 ? (
              <TableRow>
                <TableCell colSpan={7} align="center" sx={{ py: 5 }}>
                  <Typography color="text.secondary">
                    No hay solicitudes Habeas Data que coincidan con el filtro.
                  </Typography>
                </TableCell>
              </TableRow>
            ) : (
              rows.map((req) => {
                const tipoMeta = HABEAS_REQUEST_TIPO_META[req.tipo];
                const estMeta = HABEAS_REQUEST_ESTADO_META[req.estado];
                const semMeta = HABEAS_SEMAFORO_META[req.semaforo_plazo] ?? {
                  label: req.semaforo_plazo,
                  color: "default" as const,
                };
                return (
                  <TableRow key={req.id} hover>
                    <TableCell>
                      <code>{req.codigo}</code>
                    </TableCell>
                    <TableCell>
                      {req.contacto ? (
                        <Link
                          href={`/contactos/${req.contacto}`}
                          style={{ fontWeight: 650, textDecoration: "none", color: "inherit" }}
                        >
                          {req.contacto_nombre || req.contacto_resumen}
                        </Link>
                      ) : (
                        <Typography variant="body2" color="text.secondary">
                          {req.contacto_resumen || `Contacto #${req.contacto_id_snapshot ?? "—"}`}
                        </Typography>
                      )}
                      {req.solicitante_nombre && (
                        <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                          Solicitante: {req.solicitante_nombre}
                        </Typography>
                      )}
                    </TableCell>
                    <TableCell>
                      <Chip size="small" color={tipoMeta.color} variant="outlined" label={tipoMeta.label} />
                    </TableCell>
                    <TableCell>
                      <Chip size="small" color={estMeta.color} label={estMeta.label} />
                    </TableCell>
                    <TableCell>
                      <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap" }}>
                        <Typography variant="body2">{formatDate(req.fecha_limite)}</Typography>
                        {req.semaforo_plazo !== "cerrada" && (
                          <Chip
                            size="small"
                            color={semMeta.color}
                            variant="outlined"
                            label={
                              req.dias_restantes < 0
                                ? `${semMeta.label} (${Math.abs(req.dias_restantes)}d)`
                                : `${semMeta.label} (${req.dias_restantes}d)`
                            }
                          />
                        )}
                      </Box>
                    </TableCell>
                    <TableCell>{formatDateTime(req.creado_en)}</TableCell>
                    <TableCell align="right">
                      <Box sx={{ display: "inline-flex", gap: 0.5, alignItems: "center" }}>
                        <Tooltip title="Ver detalle">
                          <IconButton size="small" onClick={() => setDetailTarget(req)}>
                            <Eye size={16} />
                          </IconButton>
                        </Tooltip>

                        {canManage && req.estado === "pendiente" && (
                          <>
                            <Tooltip title="Aprobar">
                              <IconButton
                                size="small"
                                color="success"
                                onClick={() => {
                                  setDecisionNota("");
                                  setEjecutarAhora(false);
                                  setDecisionTarget({ req, mode: "aprobar" });
                                }}
                              >
                                <CheckCircle2 size={16} />
                              </IconButton>
                            </Tooltip>
                            <Tooltip title="Rechazar">
                              <IconButton
                                size="small"
                                color="error"
                                onClick={() => {
                                  setDecisionNota("");
                                  setDecisionTarget({ req, mode: "rechazar" });
                                }}
                              >
                                <XCircle size={16} />
                              </IconButton>
                            </Tooltip>
                          </>
                        )}

                        {canManage &&
                          req.tipo === "exportar" &&
                          (req.estado === "aprobada" || req.estado === "completada") &&
                          req.contacto && (
                            <Tooltip title="Descargar exportación (JSON / CSV)">
                              <IconButton
                                size="small"
                                color="primary"
                                onClick={(e) =>
                                  setDownloadAnchor({ el: e.currentTarget, req })
                                }
                              >
                                <Download size={16} />
                              </IconButton>
                            </Tooltip>
                          )}

                        {canManage && req.estado === "aprobada" && req.tipo !== "exportar" && (
                          <Tooltip title="Ejecutar acción">
                            <IconButton
                              size="small"
                              color="warning"
                              onClick={() => setExecuteTarget(req)}
                            >
                              <Play size={16} />
                            </IconButton>
                          </Tooltip>
                        )}
                      </Box>
                    </TableCell>
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
      </TableContainer>

      {totalPages > 1 && (
        <Box sx={{ display: "flex", justifyContent: "center" }}>
          <Pagination
            count={totalPages}
            page={filters.page ?? 1}
            onChange={(_, page) => setFilters((f) => ({ ...f, page }))}
            color="primary"
          />
        </Box>
      )}

      {/* Menú de descarga JSON / CSV */}
      <Menu
        anchorEl={downloadAnchor?.el}
        open={Boolean(downloadAnchor)}
        onClose={() => setDownloadAnchor(null)}
      >
        <MenuItem
          onClick={() => downloadAnchor && handleDownload(downloadAnchor.req, "json")}
        >
          Descargar JSON completo (.json)
        </MenuItem>
        <MenuItem
          onClick={() => downloadAnchor && handleDownload(downloadAnchor.req, "csv")}
        >
          Descargar CSV legible (.csv)
        </MenuItem>
      </Menu>

      {/* Dialogo nueva solicitud */}
      <HabeasDataRequestDialog open={createOpen} onClose={() => setCreateOpen(false)} />

      {/* Dialogo Aprobar / Rechazar / Cancelar */}
      <Dialog
        open={Boolean(decisionTarget)}
        onClose={() => setDecisionTarget(null)}
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle sx={{ fontWeight: 750 }}>
          {decisionTarget?.mode === "aprobar"
            ? `Aprobar solicitud ${decisionTarget.req.codigo}`
            : decisionTarget?.mode === "rechazar"
              ? `Rechazar solicitud ${decisionTarget.req.codigo}`
              : `Cancelar solicitud ${decisionTarget?.req.codigo ?? ""}`}
        </DialogTitle>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Alert severity={decisionTarget?.mode === "rechazar" ? "warning" : "info"}>
            Contacto: <strong>{decisionTarget?.req.contacto_resumen}</strong> · Tipo:{" "}
            <strong>
              {decisionTarget ? HABEAS_REQUEST_TIPO_META[decisionTarget.req.tipo].label : ""}
            </strong>
          </Alert>
          <TextField
            label={
              decisionTarget?.mode === "rechazar"
                ? "Motivo del rechazo (obligatorio)"
                : "Nota de decisión (opcional)"
            }
            multiline
            minRows={3}
            fullWidth
            value={decisionNota}
            onChange={(e) => setDecisionNota(e.target.value)}
          />
          {decisionTarget?.mode === "aprobar" && decisionTarget.req.tipo !== "exportar" && (
            <FormControlLabel
              control={
                <Checkbox
                  checked={ejecutarAhora}
                  onChange={(e) => setEjecutarAhora(e.target.checked)}
                />
              }
              label={
                decisionTarget.req.tipo === "eliminar"
                  ? "Ejecutar eliminación definitiva inmediatamente tras aprobar"
                  : "Ejecutar anonimización inmediatamente tras aprobar"
              }
            />
          )}
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={() => setDecisionTarget(null)} disabled={decisionMutation.isPending}>
            Cerrar
          </Button>
          <Button
            variant="contained"
            color={decisionTarget?.mode === "rechazar" ? "error" : "primary"}
            disabled={
              decisionMutation.isPending ||
              (decisionTarget?.mode === "rechazar" && decisionNota.trim().length < 3)
            }
            onClick={() => decisionMutation.mutate()}
          >
            {decisionMutation.isPending ? "Guardando..." : "Confirmar"}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Dialogo confirmar ejecución */}
      <Dialog
        open={Boolean(executeTarget)}
        onClose={() => setExecuteTarget(null)}
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle sx={{ fontWeight: 750 }}>
          Ejecutar solicitud {executeTarget?.codigo}
        </DialogTitle>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
          <Alert severity={executeTarget?.tipo === "eliminar" ? "error" : "warning"}>
            {executeTarget?.tipo === "eliminar"
              ? "ATENCIÓN: Esta acción eliminará definitivamente el contacto, sus conversaciones, mensajes, consentimientos y casos vinculados. Es irreversible."
              : "ATENCIÓN: Esta acción anonimizará todos los datos personales del contacto y sus conversaciones, conservando únicamente estadísticas agregadas."}
          </Alert>
          <Typography variant="body2">
            Contacto: <strong>{executeTarget?.contacto_resumen}</strong>
          </Typography>
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={() => setExecuteTarget(null)} disabled={executeMutation.isPending}>
            Cancelar
          </Button>
          <Button
            variant="contained"
            color={executeTarget?.tipo === "eliminar" ? "error" : "warning"}
            disabled={executeMutation.isPending}
            onClick={() => executeTarget && executeMutation.mutate(executeTarget)}
          >
            {executeMutation.isPending ? "Ejecutando..." : "Confirmar ejecución"}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Dialogo detalle */}
      <Dialog
        open={Boolean(detailTarget)}
        onClose={() => setDetailTarget(null)}
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle sx={{ fontWeight: 750 }}>
          Detalle de Solicitud {detailTarget?.codigo}
        </DialogTitle>
        {detailTarget && (
          <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
            <Typography variant="body2">
              <strong>Contacto:</strong> {detailTarget.contacto_resumen || "—"}
            </Typography>
            <Typography variant="body2">
              <strong>Tipo:</strong> {HABEAS_REQUEST_TIPO_META[detailTarget.tipo].label}
            </Typography>
            <Typography variant="body2">
              <strong>Estado:</strong> {HABEAS_REQUEST_ESTADO_META[detailTarget.estado].label}
            </Typography>
            <Typography variant="body2">
              <strong>Canal:</strong> {detailTarget.canal_solicitud || "manual"}
            </Typography>
            <Typography variant="body2">
              <strong>Solicitante:</strong> {detailTarget.solicitante_nombre || "—"}
              {detailTarget.solicitante_identificacion
                ? ` (${detailTarget.solicitante_identificacion})`
                : ""}
            </Typography>
            <Typography variant="body2">
              <strong>Fecha límite:</strong> {formatDate(detailTarget.fecha_limite)}
            </Typography>
            <Typography variant="body2">
              <strong>Creada:</strong> {formatDateTime(detailTarget.creado_en)}
              {detailTarget.solicitado_por_nombre ? ` · ${detailTarget.solicitado_por_nombre}` : ""}
            </Typography>
            {detailTarget.aprobada_en && (
              <Typography variant="body2">
                <strong>Aprobada:</strong> {formatDateTime(detailTarget.aprobada_en)}
                {detailTarget.aprobado_por_nombre ? ` · ${detailTarget.aprobado_por_nombre}` : ""}
              </Typography>
            )}
            {detailTarget.rechazada_en && (
              <Typography variant="body2">
                <strong>Rechazada:</strong> {formatDateTime(detailTarget.rechazada_en)}
                {detailTarget.aprobado_por_nombre ? ` · ${detailTarget.aprobado_por_nombre}` : ""}
              </Typography>
            )}
            {detailTarget.completada_en && (
              <Typography variant="body2">
                <strong>Completada:</strong> {formatDateTime(detailTarget.completada_en)}
                {detailTarget.ejecutado_por_nombre
                  ? ` · ${detailTarget.ejecutado_por_nombre}`
                  : ""}
              </Typography>
            )}
            {detailTarget.motivo && (
              <Box>
                <Typography variant="caption" color="text.secondary">
                  Motivo
                </Typography>
                <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
                  {detailTarget.motivo}
                </Typography>
              </Box>
            )}
            {detailTarget.decision_nota && (
              <Box>
                <Typography variant="caption" color="text.secondary">
                  Nota de decisión
                </Typography>
                <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
                  {detailTarget.decision_nota}
                </Typography>
              </Box>
            )}
            {Boolean(detailTarget.resultado_resumen) &&
              typeof detailTarget.resultado_resumen === "object" &&
              Object.keys(detailTarget.resultado_resumen as Record<string, unknown>).length > 0 && (
                <Box>
                  <Typography variant="caption" color="text.secondary">
                    Resumen de ejecución
                  </Typography>
                  <Paper variant="outlined" sx={{ p: 1.25, mt: 0.5, bgcolor: "action.hover" }}>
                    <Typography variant="caption" component="pre" sx={{ m: 0, whiteSpace: "pre-wrap" }}>
                      {JSON.stringify(detailTarget.resultado_resumen, null, 2)}
                    </Typography>
                  </Paper>
                </Box>
              )}
          </DialogContent>
        )}
        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={() => setDetailTarget(null)}>Cerrar</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
