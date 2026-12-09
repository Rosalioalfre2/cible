"use client";

import { useState } from "react";
import { ContactSummariesTab, ContactTimelineTab } from "./ContactTimelineTabs";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Avatar,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Divider,
  Grid,
  Menu,
  MenuItem,
  Skeleton,
  Tab,
  Tabs,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import {
  Archive,
  ArchiveRestore,
  ArrowLeft,
  Building2,
  CalendarClock,
  Download,
  Edit2,
  FileLock2,
  FolderKanban,
  History,
  Mail,
  MapPin,
  Phone,
  ShieldCheck,
} from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDate, formatDateTime } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import {
  archiveContact,
  downloadHabeasRequestExport,
  exportContactFullData,
  getContact360,
  listActiveUsers,
  listAlliedOrgs,
  listContactTags,
  listCustomFieldDefinitions,
  restoreContact,
} from "../api";
import {
  HABEAS_DATA_META,
  HABEAS_REQUEST_ESTADO_META,
  HABEAS_REQUEST_TIPO_META,
  HABEAS_SEMAFORO_META,
} from "../constants";
import type {
  Contact360ActivityItem,
  Contact360CaseItem,
  Contact360HistoryItem,
  Contact360Metrics,
} from "../types";
import { ContactFormDialog } from "./ContactFormDialog";
import { HabeasDataDialog } from "./HabeasDataDialog";
import { HabeasDataRequestDialog } from "./HabeasDataRequestDialog";

const SEMAFORO_BADGE: Record<string, { label: string; color: "error" | "warning" | "success" | "default" }> = {
  vencida: { label: "Vencida", color: "error" },
  hoy: { label: "Hoy", color: "warning" },
  futura: { label: "Futura", color: "success" },
};

export function Contact360View({ contactId }: { contactId: number }) {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canEdit = hasPermission(PERMISOS.contactos.contacto.editar);
  const canDelete = hasPermission(PERMISOS.contactos.contacto.eliminar);
  const canViewHabeasReq = hasPermission(PERMISOS.contactos.habeasData.ver);
  const canManageHabeasReq = hasPermission(PERMISOS.contactos.habeasData.gestionar);

  const [tab, setTab] = useState(0);
  const [editOpen, setEditOpen] = useState(false);
  const [habeasOpen, setHabeasOpen] = useState(false);
  const [arcoOpen, setArcoOpen] = useState(false);
  const [exportAnchor, setExportAnchor] = useState<null | HTMLElement>(null);
  const [exportingData, setExportingData] = useState(false);

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["contacts", "360", contactId],
    queryFn: () => getContact360(contactId),
    enabled: Number.isFinite(contactId) && contactId > 0,
  });

  const { data: tagsData } = useQuery({
    queryKey: ["contacts", "tags"],
    queryFn: () => listContactTags(),
    enabled: editOpen,
  });

  const { data: orgsData } = useQuery({
    queryKey: ["contacts", "allied-orgs", "all"],
    queryFn: () => listAlliedOrgs({ page_size: 100 }),
    enabled: editOpen,
  });

  const { data: usersData } = useQuery({
    queryKey: ["core", "active-users"],
    queryFn: () => listActiveUsers(),
    enabled: editOpen,
  });

  const { data: defsData } = useQuery({
    queryKey: ["contacts", "custom-fields", "contacto"],
    queryFn: () => listCustomFieldDefinitions("contacto", true),
    enabled: editOpen,
  });

  const archiveMutation = useMutation({
    mutationFn: () => archiveContact(contactId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess("Contacto archivado.");
    },
    onError: (err) => notifyError(err, "No se pudo archivar el contacto."),
  });

  const restoreMutation = useMutation({
    mutationFn: () => restoreContact(contactId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] });
      notifySuccess("Contacto restaurado.");
    },
    onError: (err) => notifyError(err, "No se pudo restaurar el contacto."),
  });

  if (isLoading) {
    return (
      <Box sx={{ maxWidth: 1200, mx: "auto", display: "flex", flexDirection: "column", gap: 2 }}>
        <Skeleton variant="rounded" height={110} />
        <Skeleton variant="rounded" height={90} />
        <Skeleton variant="rounded" height={340} />
      </Box>
    );
  }

  if (isError || !data) {
    return (
      <Box sx={{ maxWidth: 900, mx: "auto", display: "flex", flexDirection: "column", gap: 2 }}>
        <Button component={Link} href="/contactos" startIcon={<ArrowLeft size={16} />} sx={{ alignSelf: "flex-start" }}>
          Volver a contactos
        </Button>
        <Alert severity="error">
          No se pudo cargar la ficha 360° del contacto.{" "}
          {error instanceof Error ? error.message : ""}
        </Alert>
      </Box>
    );
  }

  const contact = data.contacto;
  const defs = data.definiciones_campos ?? [];
  const hdHistory = data.historial_habeas_data ?? [];
  const hdRequests = data.solicitudes_habeas_data ?? [];
  const casos = (data.casos ?? []) as unknown as Contact360CaseItem[];
  const actividades = (data.actividades_proximas ?? []) as unknown as Contact360ActivityItem[];
  const cambios = (data.historial_cambios ?? []) as unknown as Contact360HistoryItem[];
  const metricas = (data.metricas ?? {}) as Contact360Metrics;

  const handleExportFull = async (formato: "json" | "csv") => {
    setExportAnchor(null);
    setExportingData(true);
    try {
      await exportContactFullData(contact.id, formato);
      notifySuccess(`Exportación Habeas Data (${formato.toUpperCase()}) descargada.`);
    } catch (err) {
      notifyError(err, "No se pudo exportar los datos del contacto.");
    } finally {
      setExportingData(false);
    }
  };

  const hdMeta = HABEAS_DATA_META[contact.habeas_data_estado ?? "pendiente"];
  const dynValues =
    contact.campos_dinamicos && typeof contact.campos_dinamicos === "object"
      ? (contact.campos_dinamicos as Record<string, unknown>)
      : {};

  return (
    <Box sx={{ maxWidth: 1200, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 1.5 }}>
        <Button component={Link} href="/contactos" startIcon={<ArrowLeft size={16} />} size="small">
          Directorio de contactos
        </Button>
        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
          {canManageHabeasReq && (
            <>
              <Button
                variant="outlined"
                size="small"
                startIcon={<Download size={15} />}
                onClick={(e) => setExportAnchor(e.currentTarget)}
                disabled={exportingData}
              >
                {exportingData ? "Exportando..." : "Exportar datos"}
              </Button>
              <Menu
                anchorEl={exportAnchor}
                open={Boolean(exportAnchor)}
                onClose={() => setExportAnchor(null)}
              >
                <MenuItem onClick={() => handleExportFull("json")}>JSON completo (.json)</MenuItem>
                <MenuItem onClick={() => handleExportFull("csv")}>CSV legible (.csv)</MenuItem>
              </Menu>
              <Button
                variant="outlined"
                size="small"
                startIcon={<FileLock2 size={15} />}
                onClick={() => setArcoOpen(true)}
              >
                Solicitud ARCO
              </Button>
            </>
          )}
          {canEdit && (
            <>
              <Button
                variant="outlined"
                size="small"
                startIcon={<ShieldCheck size={15} />}
                onClick={() => setHabeasOpen(true)}
              >
                Habeas Data
              </Button>
              <Button
                variant="contained"
                size="small"
                startIcon={<Edit2 size={15} />}
                onClick={() => setEditOpen(true)}
              >
                Editar contacto
              </Button>
            </>
          )}
          {contact.activo === false
            ? canEdit && (
                <Button
                  variant="outlined"
                  color="success"
                  size="small"
                  startIcon={<ArchiveRestore size={15} />}
                  onClick={() => restoreMutation.mutate()}
                  disabled={restoreMutation.isPending}
                >
                  Restaurar
                </Button>
              )
            : canDelete && (
                <Button
                  variant="outlined"
                  color="error"
                  size="small"
                  startIcon={<Archive size={15} />}
                  onClick={() => {
                    if (window.confirm(`¿Archivar el contacto "${contact.nombre_completo}"?`)) {
                      archiveMutation.mutate();
                    }
                  }}
                  disabled={archiveMutation.isPending}
                >
                  Archivar
                </Button>
              )}
        </Box>
      </Box>

      {/* Cabecera 360° */}
      <Card variant="outlined">
        <CardContent sx={{ display: "flex", flexWrap: "wrap", gap: 2.5, alignItems: "center" }}>
          <Avatar sx={{ width: 64, height: 64, bgcolor: "primary.main", fontSize: 22, fontWeight: 800 }}>
            {contact.nombre_completo.slice(0, 2).toUpperCase()}
          </Avatar>
          <Box sx={{ flex: 1, minWidth: 240 }}>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                {contact.nombre_completo}
              </Typography>
              <Chip size="small" color={hdMeta.color} label={`Habeas Data: ${hdMeta.label}`} />
              {contact.activo === false && <Chip size="small" color="default" label="Archivado" />}
            </Box>
            <Box sx={{ display: "flex", gap: 2, flexWrap: "wrap", mt: 0.75, color: "text.secondary" }}>
              {contact.correo && (
                <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                  <Mail size={14} />
                  <Typography variant="body2">{contact.correo}</Typography>
                </Box>
              )}
              {contact.telefono && (
                <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                  <Phone size={14} />
                  <Typography variant="body2">{contact.telefono}</Typography>
                </Box>
              )}
              {contact.organizacion_aliada_nombre && (
                <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                  <Building2 size={14} />
                  <Typography variant="body2">{contact.organizacion_aliada_nombre}</Typography>
                </Box>
              )}
              {(contact.ciudad || contact.pais) && (
                <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                  <MapPin size={14} />
                  <Typography variant="body2">
                    {[contact.ciudad, contact.pais].filter(Boolean).join(", ")}
                  </Typography>
                </Box>
              )}
            </Box>
            {contact.etiquetas_detalle.length > 0 && (
              <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", mt: 1 }}>
                {contact.etiquetas_detalle.map((tag) => (
                  <Chip
                    key={tag.id}
                    size="small"
                    variant="outlined"
                    label={tag.nombre}
                    sx={{
                      bgcolor: tag.color ? `${tag.color}22` : undefined,
                      borderColor: tag.color || undefined,
                    }}
                  />
                ))}
              </Box>
            )}
          </Box>
        </CardContent>
      </Card>

      {/* Métricas 360° */}
      <Grid container spacing={2}>
        {[
          { label: "Total casos", value: metricas.total_casos ?? 0, color: "text.primary" },
          { label: "Casos abiertos", value: metricas.casos_abiertos ?? 0, color: "primary.main" },
          { label: "Actividades vencidas", value: metricas.actividades_vencidas ?? 0, color: "error.main" },
          { label: "Actividades hoy", value: metricas.actividades_hoy ?? 0, color: "warning.main" },
          { label: "Actividades futuras", value: metricas.actividades_futuras ?? 0, color: "success.main" },
        ].map((m) => (
          <Grid size={{ xs: 6, sm: 4, md: 2.4 }} key={m.label}>
            <Card variant="outlined">
              <CardContent sx={{ py: 1.5 }}>
                <Typography variant="h5" sx={{ fontWeight: 800, color: m.color }}>
                  {m.value}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  {m.label}
                </Typography>
              </CardContent>
            </Card>
          </Grid>
        ))}
      </Grid>

      <Card variant="outlined">
        <Tabs
          value={tab}
          onChange={(_, v) => setTab(v)}
          variant="scrollable"
          scrollButtons="auto"
          sx={{ borderBottom: 1, borderColor: "divider", px: 2 }}
        >
          <Tab label="Ficha y Campos Dinámicos" />
          <Tab label={`Casos y Actividades (${casos.length})`} />
          <Tab label={`Habeas Data (${hdHistory.length + hdRequests.length})`} />
          <Tab label={`Historial de Cambios (${cambios.length})`} />
          <Tab label="Línea de tiempo" />
          <Tab label={`Resúmenes de IA (${(data.resumenes_ia ?? []).length})`} />
        </Tabs>

        <CardContent>
          {tab === 4 && <ContactTimelineTab contactId={contactId} />}
          {tab === 5 && <ContactSummariesTab resumenes={data.resumenes_ia ?? []} />}
          {tab === 0 && (
            <Grid container spacing={3}>
              <Grid size={{ xs: 12, md: 6 }}>
                <Typography variant="subtitle2" sx={{ fontWeight: 750, mb: 1.5 }}>
                  Datos Omnicanal y Gestión
                </Typography>
                <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
                  <Typography variant="body2">
                    <strong>Cargo:</strong> {contact.cargo || "—"}
                  </Typography>
                  <Typography variant="body2">
                    <strong>Responsable:</strong> {contact.propietario_nombre || "Sin asignar"}
                  </Typography>
                  <Typography variant="body2">
                    <strong>Canal origen:</strong> {contact.canal_origen || "manual"}
                  </Typography>
                  <Typography variant="body2">
                    <strong>WhatsApp ID:</strong> {contact.whatsapp_id || "—"}
                  </Typography>
                  <Typography variant="body2">
                    <strong>Instagram:</strong> {contact.instagram_handle || "—"}
                  </Typography>
                  <Typography variant="body2">
                    <strong>Messenger PSID:</strong> {contact.facebook_psid || "—"}
                  </Typography>
                  <Divider sx={{ my: 1 }} />
                  <Typography variant="body2">
                    <strong>Creado:</strong> {formatDateTime(contact.creado_en)}
                  </Typography>
                  <Typography variant="body2">
                    <strong>Actualizado:</strong> {formatDateTime(contact.actualizado_en)}
                  </Typography>
                </Box>
                {contact.notas && (
                  <Box sx={{ mt: 2 }}>
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 0.5 }}>
                      Notas
                    </Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: "pre-wrap" }}>
                      {contact.notas}
                    </Typography>
                  </Box>
                )}
              </Grid>

              <Grid size={{ xs: 12, md: 6 }}>
                <Typography variant="subtitle2" sx={{ fontWeight: 750, mb: 1.5 }}>
                  Campos Dinámicos
                </Typography>
                {defs.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">
                    No hay campos dinámicos configurados para contactos.
                  </Typography>
                ) : (
                  <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
                    {defs.map((d) => {
                      const val = dynValues[d.clave];
                      let display = "—";
                      if (d.tipo === "booleano") {
                        display = val ? "Sí" : "No";
                      } else if (d.tipo === "fecha" && typeof val === "string" && val) {
                        display = formatDate(val);
                      } else if (val !== undefined && val !== null && val !== "") {
                        display = String(val);
                      }
                      return (
                        <Box
                          key={d.id}
                          sx={{
                            display: "flex",
                            justifyContent: "space-between",
                            py: 0.75,
                            borderBottom: 1,
                            borderColor: "divider",
                          }}
                        >
                          <Typography variant="body2" color="text.secondary">
                            {d.etiqueta}
                          </Typography>
                          <Typography variant="body2" sx={{ fontWeight: 600 }}>
                            {display}
                          </Typography>
                        </Box>
                      );
                    })}
                  </Box>
                )}
              </Grid>
            </Grid>
          )}

          {tab === 1 && (
            <Grid container spacing={3}>
              <Grid size={{ xs: 12, lg: 7 }}>
                <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1.5 }}>
                  <FolderKanban size={18} />
                  <Typography variant="subtitle2" sx={{ fontWeight: 750 }}>
                    Casos / Seguimiento vinculados
                  </Typography>
                </Box>
                {casos.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">
                    Este contacto aún no tiene casos asociados.
                  </Typography>
                ) : (
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>Caso</TableCell>
                        <TableCell>Tablero / Etapa</TableCell>
                        <TableCell>Responsable</TableCell>
                        <TableCell>Actualizado</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {casos.map((c) => (
                        <TableRow key={c.id} hover>
                          <TableCell>
                            <Link
                              href={`/seguimiento?caso=${c.id}`}
                              style={{ fontWeight: 700, textDecoration: "none", color: "inherit" }}
                            >
                              <code>{c.codigo}</code> · {c.titulo}
                            </Link>
                          </TableCell>
                          <TableCell>
                            <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                              {c.tablero}
                            </Typography>
                            <Chip
                              size="small"
                              label={c.etapa}
                              sx={{
                                bgcolor: c.etapa_color ? `${c.etapa_color}22` : undefined,
                                borderColor: c.etapa_color || undefined,
                              }}
                              variant="outlined"
                            />
                          </TableCell>
                          <TableCell>{c.asignado_a || c.departamento || "—"}</TableCell>
                          <TableCell>{formatDateTime(c.actualizado_en)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </Grid>

              <Grid size={{ xs: 12, lg: 5 }}>
                <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1.5 }}>
                  <CalendarClock size={18} />
                  <Typography variant="subtitle2" sx={{ fontWeight: 750 }}>
                    Próximas Actividades (Semáforo)
                  </Typography>
                </Box>
                {actividades.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">
                    No hay actividades pendientes.
                  </Typography>
                ) : (
                  <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
                    {actividades.map((act) => {
                      const badge = SEMAFORO_BADGE[act.semaforo] ?? {
                        label: act.semaforo,
                        color: "default" as const,
                      };
                      return (
                        <Box
                          key={act.id}
                          sx={{ p: 1.25, border: 1, borderColor: "divider", borderRadius: 1.5 }}
                        >
                          <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 1 }}>
                            <Typography variant="body2" sx={{ fontWeight: 700 }}>
                              {act.tipo}: {act.resumen}
                            </Typography>
                            <Chip size="small" color={badge.color} label={badge.label} />
                          </Box>
                          <Typography variant="caption" color="text.secondary">
                            {act.caso_codigo} · Vence: {formatDate(act.fecha_vencimiento)}
                            {act.hora_vencimiento ? ` ${act.hora_vencimiento}` : ""}
                            {act.asignado_a ? ` · ${act.asignado_a}` : ""}
                          </Typography>
                        </Box>
                      );
                    })}
                  </Box>
                )}
              </Grid>
            </Grid>
          )}

          {tab === 2 && (
            <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 1 }}>
                <Typography variant="body2" color="text.secondary">
                  Estado actual: <strong>{hdMeta.label}</strong>
                  {contact.habeas_data_fecha
                    ? ` · Último cambio: ${formatDateTime(contact.habeas_data_fecha)}`
                    : ""}
                </Typography>
                {canEdit && (
                  <Button
                    size="small"
                    variant="outlined"
                    startIcon={<ShieldCheck size={15} />}
                    onClick={() => setHabeasOpen(true)}
                  >
                    Registrar cambio Opt-In / Opt-Out
                  </Button>
                )}
              </Box>
              {hdHistory.length === 0 ? (
                <Typography variant="body2" color="text.secondary">
                  Sin registros en la bitácora Habeas Data.
                </Typography>
              ) : (
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Fecha</TableCell>
                      <TableCell>Estado</TableCell>
                      <TableCell>Canal / Fuente</TableCell>
                      <TableCell>Evidencia</TableCell>
                      <TableCell>Registrado por</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {hdHistory.map((r) => {
                      const st = HABEAS_DATA_META[r.estado] ?? HABEAS_DATA_META.pendiente;
                      return (
                        <TableRow key={r.id}>
                          <TableCell>{formatDateTime(r.creado_en)}</TableCell>
                          <TableCell>
                            <Chip size="small" color={st.color} label={st.label} />
                          </TableCell>
                          <TableCell>
                            {r.canal || "manual"}
                            {r.fuente ? ` · ${r.fuente}` : ""}
                          </TableCell>
                          <TableCell>{r.evidencia || "—"}</TableCell>
                          <TableCell>
                            {r.registrado_por_nombre || "Sistema"}
                            {r.ip ? ` (${r.ip})` : ""}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              )}

              <Divider sx={{ my: 1 }} />
              <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 1 }}>
                <Typography variant="subtitle2" sx={{ fontWeight: 750 }}>
                  Solicitudes ARCO (Exportación, Anonimización y Eliminación)
                </Typography>
                <Box sx={{ display: "flex", gap: 1 }}>
                  {canViewHabeasReq && (
                    <Button component={Link} href="/contactos/solicitudes" size="small">
                      Ir a bandeja de solicitudes
                    </Button>
                  )}
                  {canManageHabeasReq && (
                    <Button
                      size="small"
                      variant="outlined"
                      startIcon={<FileLock2 size={15} />}
                      onClick={() => setArcoOpen(true)}
                    >
                      Nueva solicitud ARCO
                    </Button>
                  )}
                </Box>
              </Box>
              {hdRequests.length === 0 ? (
                <Typography variant="body2" color="text.secondary">
                  Este contacto no tiene solicitudes ARCO registradas.
                </Typography>
              ) : (
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Código</TableCell>
                      <TableCell>Tipo</TableCell>
                      <TableCell>Estado</TableCell>
                      <TableCell>Fecha límite</TableCell>
                      <TableCell>Creada</TableCell>
                      <TableCell align="right">Exportación</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {hdRequests.map((req) => {
                      const tMeta = HABEAS_REQUEST_TIPO_META[req.tipo];
                      const eMeta = HABEAS_REQUEST_ESTADO_META[req.estado];
                      const sMeta = HABEAS_SEMAFORO_META[req.semaforo_plazo];
                      return (
                        <TableRow key={req.id}>
                          <TableCell>
                            <code>{req.codigo}</code>
                          </TableCell>
                          <TableCell>
                            <Chip size="small" color={tMeta.color} variant="outlined" label={tMeta.label} />
                          </TableCell>
                          <TableCell>
                            <Chip size="small" color={eMeta.color} label={eMeta.label} />
                          </TableCell>
                          <TableCell>
                            {formatDate(req.fecha_limite)}{" "}
                            {sMeta && req.semaforo_plazo !== "cerrada" && (
                              <Chip size="small" color={sMeta.color} variant="outlined" label={sMeta.label} />
                            )}
                          </TableCell>
                          <TableCell>{formatDateTime(req.creado_en)}</TableCell>
                          <TableCell align="right">
                            {canManageHabeasReq &&
                            req.tipo === "exportar" &&
                            (req.estado === "aprobada" || req.estado === "completada") ? (
                              <Box sx={{ display: "inline-flex", gap: 0.5 }}>
                                <Button
                                  size="small"
                                  onClick={() =>
                                    downloadHabeasRequestExport(req.id, "json").catch((err) =>
                                      notifyError(err, "Error al descargar JSON."),
                                    )
                                  }
                                >
                                  JSON
                                </Button>
                                <Button
                                  size="small"
                                  onClick={() =>
                                    downloadHabeasRequestExport(req.id, "csv").catch((err) =>
                                      notifyError(err, "Error al descargar CSV."),
                                    )
                                  }
                                >
                                  CSV
                                </Button>
                              </Box>
                            ) : (
                              "—"
                            )}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              )}
            </Box>
          )}

          {tab === 3 && (
            <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <History size={18} />
                <Typography variant="subtitle2" sx={{ fontWeight: 750 }}>
                  Auditoría de cambios (django-simple-history)
                </Typography>
              </Box>
              {cambios.length === 0 ? (
                <Typography variant="body2" color="text.secondary">
                  Sin historial de cambios registrado.
                </Typography>
              ) : (
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Fecha</TableCell>
                      <TableCell>Tipo</TableCell>
                      <TableCell>Usuario</TableCell>
                      <TableCell>Estado Habeas</TableCell>
                      <TableCell>Motivo</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {cambios.map((h) => (
                      <TableRow key={h.history_id}>
                        <TableCell>{formatDateTime(h.history_date)}</TableCell>
                        <TableCell>{h.history_type === "+" ? "Creación" : "Actualización"}</TableCell>
                        <TableCell>{h.usuario || "Sistema"}</TableCell>
                        <TableCell>{h.habeas_data_estado || "—"}</TableCell>
                        <TableCell>{h.razon || "—"}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </Box>
          )}
        </CardContent>
      </Card>

      <ContactFormDialog
        open={editOpen}
        onClose={() => setEditOpen(false)}
        contact={contact}
        tags={tagsData?.results ?? []}
        alliedOrgs={orgsData?.results ?? []}
        users={usersData ?? []}
        customFields={defsData?.results ?? defs}
      />

      <HabeasDataDialog
        open={habeasOpen}
        onClose={() => setHabeasOpen(false)}
        contactId={contact.id}
        contactName={contact.nombre_completo}
        currentEstado={contact.habeas_data_estado}
      />

      <HabeasDataRequestDialog
        open={arcoOpen}
        onClose={() => setArcoOpen(false)}
        fixedContact={contact}
      />
    </Box>
  );
}
