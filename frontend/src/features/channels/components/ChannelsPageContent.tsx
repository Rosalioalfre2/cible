"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Card,
  CardActions,
  CardContent,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  Grid,
  IconButton,
  InputAdornment,
  InputLabel,
  MenuItem,
  Pagination,
  Paper,
  Select,
  Skeleton,
  Tab,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  Activity,
  CheckCircle2,
  Copy,
  Eye,
  Mail,
  Pencil,
  PlugZap,
  Plus,
  QrCode,
  Radio,
  RefreshCw,
  Search,
  Send,
  ShieldAlert,
  Trash2,
  Unplug,
  Webhook,
  XCircle,
} from "lucide-react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDateTime } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import {
  connectChannelQr,
  deleteChannel,
  disconnectChannel,
  fetchChannels,
  fetchDepartments,
  fetchOutboundCaptures,
  fetchWebhookLogs,
  testChannel,
} from "../api";
import {
  CHANNEL_STATUS_META,
  CHANNEL_TYPE_META,
  type Channel,
  type ChannelEstado,
  type ChannelTestResponse,
  type ChannelTipo,
  type EvolutionQRResponse,
} from "../types";
import { ChannelFormDialog } from "./ChannelFormDialog";
import { ChannelIcon } from "./ChannelIcon";
import { ChannelQrDialog } from "./ChannelQrDialog";
import { ChannelWebhookDialog } from "./ChannelWebhookDialog";
import { ChannelWebchatInstallDialog } from "./ChannelWebchatInstallDialog";

export function ChannelsPageContent() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canManage = hasPermission(PERMISOS.canales.canal.gestionar);
  const canViewEmail = hasPermission(PERMISOS.canales.correo.ver);
  const canViewCaptures = hasPermission("canales:captura:ver");

  const [activeTab, setActiveTab] = useState(0);

  // Filters for Channels tab
  const [search, setSearch] = useState("");
  const [tipoFilter, setTipoFilter] = useState<ChannelTipo | "">("");
  const [estadoFilter, setEstadoFilter] = useState<ChannelEstado | "">("");
  const [activoFilter, setActivoFilter] = useState<"true" | "false" | "">("");
  const [page, setPage] = useState(1);

  // Filters for Captures & Webhook Logs
  const [capturesPage, setCapturesPage] = useState(1);
  const [capturesSearch, setCapturesSearch] = useState("");
  const [logsPage, setLogsPage] = useState(1);
  const [logsFirmaFilter, setLogsFirmaFilter] = useState("");

  // Dialog states
  const [formOpen, setFormOpen] = useState(false);
  const [editingChannel, setEditingChannel] = useState<Channel | null>(null);
  const [webhookChannel, setWebhookChannel] = useState<Channel | null>(null);
  const [webchatChannel, setWebchatChannel] = useState<Channel | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Channel | null>(null);

  const [qrChannel, setQrChannel] = useState<Channel | null>(null);
  const [qrData, setQrData] = useState<EvolutionQRResponse | null>(null);

  const [testResult, setTestResult] = useState<{
    channel: Channel;
    result: ChannelTestResponse;
  } | null>(null);
  const [testingId, setTestingId] = useState<number | null>(null);

  const [jsonInspect, setJsonInspect] = useState<{ title: string; payload: unknown } | null>(null);

  // Queries
  const channelsQuery = useQuery({
    queryKey: ["channels", "list", { search, tipoFilter, estadoFilter, activoFilter, page }],
    queryFn: () =>
      fetchChannels({
        search,
        tipo: tipoFilter,
        estado: estadoFilter,
        activo: activoFilter,
        page,
        page_size: 24,
      }),
  });

  const departmentsQuery = useQuery({
    queryKey: ["core", "departamentos"],
    queryFn: fetchDepartments,
  });

  const capturesQuery = useQuery({
    queryKey: ["channels", "capturas", { capturesPage, capturesSearch }],
    queryFn: () =>
      fetchOutboundCaptures({
        page: capturesPage,
        page_size: 20,
        destinatario: capturesSearch,
      }),
    enabled: activeTab === 1 && canViewCaptures,
  });

  const webhookLogsTabIndex = canViewCaptures ? 2 : 1;
  const webhookLogsQuery = useQuery({
    queryKey: ["channels", "webhook-logs", { logsPage, logsFirmaFilter }],
    queryFn: () =>
      fetchWebhookLogs({
        page: logsPage,
        page_size: 20,
        firma_valida: logsFirmaFilter,
      }),
    enabled: activeTab === webhookLogsTabIndex,
  });

  const invalidateChannels = () => {
    queryClient.invalidateQueries({ queryKey: ["channels"] });
  };

  // Mutations
  const testMutation = useMutation({
    mutationFn: async (ch: Channel) => {
      setTestingId(ch.id);
      const result = await testChannel(ch.id);
      return { channel: ch, result };
    },
    onSuccess: ({ channel, result }) => {
      setTestResult({ channel, result });
      invalidateChannels();
      if (result.ok) {
        notifySuccess(`Prueba exitosa: ${channel.nombre}`);
      } else {
        notifyError({ detail: result.detalle }, "La prueba del canal devolvió errores.");
      }
    },
    onError: (err) => {
      notifyError(err, "No se pudo completar la prueba de conexión del canal.");
      invalidateChannels();
    },
    onSettled: () => setTestingId(null),
  });

  const qrMutation = useMutation({
    mutationFn: (ch: Channel) => connectChannelQr(ch.id),
    onSuccess: (data) => {
      setQrData(data);
      invalidateChannels();
    },
    onError: (err) => {
      notifyError(err, "No se pudo generar el código QR.");
    },
  });

  const disconnectMutation = useMutation({
    mutationFn: (ch: Channel) => disconnectChannel(ch.id),
    onSuccess: (res) => {
      notifySuccess(res.detail || "Canal desconectado.");
      invalidateChannels();
    },
    onError: (err) => notifyError(err, "No se pudo desconectar el canal."),
  });

  const deleteMutation = useMutation({
    mutationFn: (ch: Channel) => deleteChannel(ch.id),
    onSuccess: () => {
      notifySuccess("Canal eliminado correctamente.");
      setDeleteTarget(null);
      invalidateChannels();
    },
    onError: (err) => notifyError(err, "No se pudo eliminar el canal."),
  });

  const handleOpenCreate = () => {
    setEditingChannel(null);
    setFormOpen(true);
  };

  const handleOpenEdit = (ch: Channel) => {
    setEditingChannel(ch);
    setFormOpen(true);
  };

  const handleOpenQr = (ch: Channel) => {
    setQrChannel(ch);
    setQrData(null);
    qrMutation.mutate(ch);
  };

  const copyText = async (value: string, label: string) => {
    try {
      await navigator.clipboard.writeText(value);
      notifySuccess(`${label} copiado al portapapeles.`);
    } catch {
      notifyError(null, "No se pudo copiar al portapapeles.");
    }
  };

  const channels = channelsQuery.data?.results ?? [];

  return (
    <PermissionGuard permission={PERMISOS.canales.canal.ver}>
      <Box sx={{ maxWidth: 1320, mx: "auto", display: "flex", flexDirection: "column", gap: 2.5 }}>
        {/* Header */}
        <Box
          sx={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            flexWrap: "wrap",
            gap: 2,
          }}
        >
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
            <Box
              sx={{
                width: 44,
                height: 44,
                borderRadius: 2.5,
                bgcolor: "primary.main",
                color: "primary.contrastText",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <Radio size={22} />
            </Box>
            <Box>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                Configuración de Canales
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Conecta y administra WhatsApp Cloud API, WhatsApp Business QR (Evolution), Instagram, Facebook Messenger, Telegram Bot, Correo Electrónico y Chat Web.
              </Typography>
            </Box>
          </Box>

          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            {canViewEmail && (
              <Button
                component={Link}
                href="/configuracion/canales/correo"
                variant="outlined"
                startIcon={<Mail size={16} />}
              >
                Configurar Correo
              </Button>
            )}
            <Button
              variant="outlined"
              startIcon={<RefreshCw size={16} />}
              onClick={invalidateChannels}
            >
              Actualizar
            </Button>
            {canManage && (
              <Button variant="contained" startIcon={<Plus size={16} />} onClick={handleOpenCreate}>
                Nuevo canal
              </Button>
            )}
          </Box>
        </Box>

        {/* Tabs */}
        <Paper variant="outlined" sx={{ px: 2 }}>
          <Tabs
            value={activeTab}
            onChange={(_, v) => setActiveTab(v)}
            variant="scrollable"
            scrollButtons="auto"
          >
            <Tab
              icon={<Radio size={15} />}
              iconPosition="start"
              label={`Canales (${channelsQuery.data?.count ?? 0})`}
            />
            {canViewCaptures && (
              <Tab icon={<Send size={15} />} iconPosition="start" label="Capturas de envío (Modo seguro)" />
            )}
            <Tab icon={<Activity size={15} />} iconPosition="start" label="Logs de Webhooks" />
          </Tabs>
        </Paper>

        {/* TAB 0: CANALES */}
        {activeTab === 0 && (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            {/* Filter bar */}
            <Paper variant="outlined" sx={{ p: 2 }}>
              <Grid container spacing={1.5} sx={{ alignItems: "center" }}>
                <Grid size={{ xs: 12, md: 4 }}>
                  <TextField
                    size="small"
                    fullWidth
                    placeholder="Buscar por nombre, teléfono o cuenta..."
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setPage(1);
                    }}
                    slotProps={{
                      input: {
                        startAdornment: (
                          <InputAdornment position="start">
                            <Search size={16} />
                          </InputAdornment>
                        ),
                      },
                    }}
                  />
                </Grid>

                <Grid size={{ xs: 12, sm: 4, md: 3 }}>
                  <FormControl size="small" fullWidth>
                    <InputLabel>Tipo de canal</InputLabel>
                    <Select
                      label="Tipo de canal"
                      value={tipoFilter}
                      onChange={(e) => {
                        setTipoFilter(e.target.value as ChannelTipo | "");
                        setPage(1);
                      }}
                    >
                      <MenuItem value="">Todos los tipos</MenuItem>
                      {(Object.keys(CHANNEL_TYPE_META) as ChannelTipo[]).map((k) => (
                        <MenuItem key={k} value={k}>
                          {CHANNEL_TYPE_META[k].label}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>

                <Grid size={{ xs: 6, sm: 4, md: 2.5 }}>
                  <FormControl size="small" fullWidth>
                    <InputLabel>Estado</InputLabel>
                    <Select
                      label="Estado"
                      value={estadoFilter}
                      onChange={(e) => {
                        setEstadoFilter(e.target.value as ChannelEstado | "");
                        setPage(1);
                      }}
                    >
                      <MenuItem value="">Todos</MenuItem>
                      {(Object.keys(CHANNEL_STATUS_META) as ChannelEstado[]).map((st) => (
                        <MenuItem key={st} value={st}>
                          {CHANNEL_STATUS_META[st].label}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>

                <Grid size={{ xs: 6, sm: 4, md: 2.5 }}>
                  <FormControl size="small" fullWidth>
                    <InputLabel>Disponibilidad</InputLabel>
                    <Select
                      label="Disponibilidad"
                      value={activoFilter}
                      onChange={(e) => {
                        setActivoFilter(e.target.value as "true" | "false" | "");
                        setPage(1);
                      }}
                    >
                      <MenuItem value="">Todos</MenuItem>
                      <MenuItem value="true">Solo activos</MenuItem>
                      <MenuItem value="false">Solo inactivos</MenuItem>
                    </Select>
                  </FormControl>
                </Grid>
              </Grid>
            </Paper>

            {channelsQuery.isError && (
              <Alert severity="error">
                No se pudo cargar la lista de canales. Intenta recargar nuevamente.
              </Alert>
            )}

            {/* Channel Cards */}
            {channelsQuery.isLoading ? (
              <Grid container spacing={2}>
                {Array.from({ length: 6 }).map((_, idx) => (
                  <Grid size={{ xs: 12, md: 6, lg: 4 }} key={idx}>
                    <Skeleton variant="rounded" height={260} />
                  </Grid>
                ))}
              </Grid>
            ) : channels.length === 0 ? (
              <Paper variant="outlined" sx={{ p: 5, textAlign: "center" }}>
                <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 0.5 }}>
                  No hay canales configurados
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Crea tu primer canal para empezar a recibir mensajes en la bandeja omnicanal.
                </Typography>
                {canManage && (
                  <Button variant="contained" startIcon={<Plus size={16} />} onClick={handleOpenCreate}>
                    Crear primer canal
                  </Button>
                )}
              </Paper>
            ) : (
              <Grid container spacing={2}>
                {channels.map((ch) => {
                  const typeMeta = CHANNEL_TYPE_META[ch.tipo];
                  const statusMeta = CHANNEL_STATUS_META[ch.estado ?? "desconectado"];
                  const isTesting = testingId === ch.id;

                  return (
                    <Grid size={{ xs: 12, md: 6, lg: 4 }} key={ch.id}>
                      <Card
                        variant="outlined"
                        sx={{
                          height: "100%",
                          display: "flex",
                          flexDirection: "column",
                          opacity: ch.activo === false ? 0.72 : 1,
                        }}
                      >
                        <CardContent sx={{ flex: 1, display: "flex", flexDirection: "column", gap: 1.5 }}>
                          <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1.5 }}>
                            <ChannelIcon tipo={ch.tipo} size={20} withBadge />
                            <Box sx={{ flex: 1, minWidth: 0 }}>
                              <Typography variant="subtitle1" noWrap sx={{ fontWeight: 750 }}>
                                {ch.nombre}
                              </Typography>
                              <Typography variant="caption" color="text.secondary" noWrap sx={{ display: "block" }}>
                                {typeMeta.label}
                              </Typography>
                            </Box>
                            <Chip size="small" color={statusMeta.color} label={statusMeta.label} />
                          </Box>

                          <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
                            <Chip
                              size="small"
                              variant="outlined"
                              color={ch.activo === false ? "default" : "primary"}
                              label={ch.activo === false ? "Inactivo" : "Activo"}
                            />
                            {ch.departamento_default_nombre && (
                              <Chip size="small" variant="outlined" label={`Área: ${ch.departamento_default_nombre}`} />
                            )}
                            {ch.tiene_access_token && (
                              <Chip size="small" variant="outlined" label={`Token: ${ch.access_token_masked}`} />
                            )}
                            {ch.tiene_app_secret && (
                              <Chip size="small" variant="outlined" color="success" label="HMAC OK" />
                            )}
                          </Box>

                          <Divider />

                          <Box sx={{ display: "flex", flexDirection: "column", gap: 0.5, fontSize: 13 }}>
                            {ch.numero_telefono && (
                              <Typography variant="body2" color="text.secondary">
                                <strong>Teléfono:</strong> {ch.numero_telefono}
                              </Typography>
                            )}
                            {ch.nombre_cuenta && (
                              <Typography variant="body2" color="text.secondary">
                                <strong>Cuenta:</strong> {ch.nombre_cuenta}
                              </Typography>
                            )}
                            {ch.external_id && (
                              <Typography variant="body2" color="text.secondary" noWrap>
                                <strong>ID Externo:</strong> <code>{ch.external_id}</code>
                              </Typography>
                            )}
                            <Typography variant="caption" color="text.secondary">
                              Último webhook: {formatDateTime(ch.ultimo_webhook_en)}
                            </Typography>
                          </Box>

                          {ch.ultimo_error && (
                            <Alert severity="error" sx={{ py: 0.25, px: 1.25, fontSize: 12 }}>
                              {ch.ultimo_error}
                            </Alert>
                          )}

                          <Box
                            sx={{
                              mt: "auto",
                              p: 1,
                              borderRadius: 1.5,
                              bgcolor: "action.hover",
                              display: "flex",
                              alignItems: "center",
                              gap: 1,
                            }}
                          >
                            <Typography
                              variant="caption"
                              noWrap
                              sx={{ flex: 1, fontFamily: "monospace", fontSize: 11 }}
                              title={ch.webhook_url}
                            >
                              {ch.webhook_url}
                            </Typography>
                            <Tooltip title="Copiar URL de webhook">
                              <IconButton size="small" onClick={() => copyText(ch.webhook_url, "URL de webhook")}>
                                <Copy size={14} />
                              </IconButton>
                            </Tooltip>
                            {ch.tipo === "webchat" && (
                              <Button size="small" onClick={() => setWebchatChannel(ch)}>
                                Instalar en mi sitio
                              </Button>
                            )}
                          </Box>
                        </CardContent>

                        <Divider />

                        <CardActions sx={{ px: 2, py: 1.25, flexWrap: "wrap", gap: 0.75, justifyContent: "space-between" }}>
                          <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
                            {canManage && (
                              <Button
                                size="small"
                                variant="contained"
                                disabled={isTesting}
                                onClick={() => testMutation.mutate(ch)}
                                startIcon={isTesting ? <CircularProgress size={14} color="inherit" /> : <PlugZap size={14} />}
                              >
                                Probar
                              </Button>
                            )}
                            {canManage && ch.tipo === "whatsapp_qr" && (
                              <Button
                                size="small"
                                variant="outlined"
                                color="success"
                                startIcon={<QrCode size={14} />}
                                onClick={() => handleOpenQr(ch)}
                              >
                                QR
                              </Button>
                            )}
                            <Tooltip title="Detalles del Webhook">
                              <IconButton size="small" onClick={() => setWebhookChannel(ch)}>
                                <Webhook size={16} />
                              </IconButton>
                            </Tooltip>
                          </Box>

                          {canManage && (
                            <Box sx={{ display: "flex", gap: 0.5 }}>
                              <Tooltip title="Editar canal">
                                <IconButton size="small" onClick={() => handleOpenEdit(ch)}>
                                  <Pencil size={16} />
                                </IconButton>
                              </Tooltip>
                              {ch.estado !== "desconectado" && (
                                <Tooltip title="Desconectar">
                                  <IconButton
                                    size="small"
                                    color="warning"
                                    onClick={() => disconnectMutation.mutate(ch)}
                                    disabled={disconnectMutation.isPending}
                                  >
                                    <Unplug size={16} />
                                  </IconButton>
                                </Tooltip>
                              )}
                              <Tooltip title="Eliminar canal">
                                <IconButton size="small" color="error" onClick={() => setDeleteTarget(ch)}>
                                  <Trash2 size={16} />
                                </IconButton>
                              </Tooltip>
                            </Box>
                          )}
                        </CardActions>
                      </Card>
                    </Grid>
                  );
                })}
              </Grid>
            )}

            {(channelsQuery.data?.total_pages ?? 1) > 1 && (
              <Box sx={{ display: "flex", justifyContent: "center", pt: 1 }}>
                <Pagination
                  count={channelsQuery.data?.total_pages ?? 1}
                  page={page}
                  onChange={(_, p) => setPage(p)}
                  color="primary"
                />
              </Box>
            )}
          </Box>
        )}

        {/* TAB 1: CAPTURAS DE ENVÍO (MODO SEGURO) */}
        {canViewCaptures && activeTab === 1 && (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 2, flexWrap: "wrap" }}>
              <TextField
                size="small"
                placeholder="Filtrar por destinatario..."
                value={capturesSearch}
                onChange={(e) => {
                  setCapturesSearch(e.target.value);
                  setCapturesPage(1);
                }}
                sx={{ minWidth: 280 }}
              />
              <Button
                size="small"
                variant="outlined"
                startIcon={<RefreshCw size={14} />}
                onClick={() => capturesQuery.refetch()}
              >
                Refrescar capturas
              </Button>
            </Box>

            <TableContainer component={Paper} variant="outlined">
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Fecha y hora</TableCell>
                    <TableCell>Canal</TableCell>
                    <TableCell>Destinatario</TableCell>
                    <TableCell>Tipo</TableCell>
                    <TableCell>Modo / Estado</TableCell>
                    <TableCell align="right">Payload</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {capturesQuery.isLoading ? (
                    Array.from({ length: 5 }).map((_, i) => (
                      <TableRow key={i}>
                        <TableCell colSpan={6}>
                          <Skeleton height={30} />
                        </TableCell>
                      </TableRow>
                    ))
                  ) : (capturesQuery.data?.results.length ?? 0) === 0 ? (
                    <TableRow>
                      <TableCell colSpan={6} align="center" sx={{ py: 4 }}>
                        <Typography color="text.secondary">
                          No hay capturas de envíos salientes registradas.
                        </Typography>
                      </TableCell>
                    </TableRow>
                  ) : (
                    capturesQuery.data?.results.map((cap) => (
                      <TableRow key={cap.id} hover>
                        <TableCell>{formatDateTime(cap.creado_en)}</TableCell>
                        <TableCell>
                          <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                            <ChannelIcon tipo={cap.canal_tipo} size={15} />
                            <Typography variant="body2">{cap.canal_nombre}</Typography>
                          </Box>
                        </TableCell>
                        <TableCell>
                          <code>{cap.destinatario}</code>
                        </TableCell>
                        <TableCell>{cap.tipo_mensaje || "text"}</TableCell>
                        <TableCell>
                          <Box sx={{ display: "flex", gap: 0.5 }}>
                            <Chip size="small" variant="outlined" label={cap.modo || "captura"} />
                            <Chip
                              size="small"
                              color={
                                cap.estado === "error"
                                  ? "error"
                                  : cap.estado === "enviado"
                                    ? "success"
                                    : "info"
                              }
                              label={cap.estado || "capturado"}
                            />
                          </Box>
                        </TableCell>
                        <TableCell align="right">
                          <Tooltip title="Inspeccionar payload">
                            <IconButton
                              size="small"
                              onClick={() =>
                                setJsonInspect({
                                  title: `Captura #${cap.id} — ${cap.canal_nombre}`,
                                  payload: {
                                    endpoint_url: cap.endpoint_url,
                                    payload: cap.payload,
                                    respuesta_simulada: cap.respuesta_simulada,
                                    error: cap.error,
                                  },
                                })
                              }
                            >
                              <Eye size={15} />
                            </IconButton>
                          </Tooltip>
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </TableContainer>

            {(capturesQuery.data?.total_pages ?? 1) > 1 && (
              <Box sx={{ display: "flex", justifyContent: "center" }}>
                <Pagination
                  count={capturesQuery.data?.total_pages ?? 1}
                  page={capturesPage}
                  onChange={(_, p) => setCapturesPage(p)}
                />
              </Box>
            )}
          </Box>
        )}

        {/* TAB 2 (or 1): WEBHOOK LOGS */}
        {activeTab === webhookLogsTabIndex && (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 2, flexWrap: "wrap" }}>
              <FormControl size="small" sx={{ minWidth: 220 }}>
                <InputLabel>Firma HMAC</InputLabel>
                <Select
                  label="Firma HMAC"
                  value={logsFirmaFilter}
                  onChange={(e) => {
                    setLogsFirmaFilter(e.target.value);
                    setLogsPage(1);
                  }}
                >
                  <MenuItem value="">Todas</MenuItem>
                  <MenuItem value="true">Firma válida</MenuItem>
                  <MenuItem value="false">Firma inválida</MenuItem>
                </Select>
              </FormControl>
              <Button
                size="small"
                variant="outlined"
                startIcon={<RefreshCw size={14} />}
                onClick={() => webhookLogsQuery.refetch()}
              >
                Refrescar logs
              </Button>
            </Box>

            <TableContainer component={Paper} variant="outlined">
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Recibido</TableCell>
                    <TableCell>Proveedor / Canal</TableCell>
                    <TableCell>Evento</TableCell>
                    <TableCell>Firma HMAC</TableCell>
                    <TableCell>Procesado</TableCell>
                    <TableCell align="right">Detalle</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {webhookLogsQuery.isLoading ? (
                    Array.from({ length: 5 }).map((_, i) => (
                      <TableRow key={i}>
                        <TableCell colSpan={6}>
                          <Skeleton height={30} />
                        </TableCell>
                      </TableRow>
                    ))
                  ) : (webhookLogsQuery.data?.results.length ?? 0) === 0 ? (
                    <TableRow>
                      <TableCell colSpan={6} align="center" sx={{ py: 4 }}>
                        <Typography color="text.secondary">
                          No hay registros de webhooks recibidos todavía.
                        </Typography>
                      </TableCell>
                    </TableRow>
                  ) : (
                    webhookLogsQuery.data?.results.map((log) => (
                      <TableRow key={log.id} hover>
                        <TableCell>{formatDateTime(log.recibido_en)}</TableCell>
                        <TableCell>
                          <Typography variant="body2" sx={{ fontWeight: 600 }}>
                            {log.proveedor}
                          </Typography>
                          <Typography variant="caption" color="text.secondary">
                            {log.canal_nombre || "Sin canal asociado"}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <code>{log.tipo_evento || "—"}</code>
                        </TableCell>
                        <TableCell>
                          <Chip
                            size="small"
                            color={log.firma_valida ? "success" : "error"}
                            icon={log.firma_valida ? <CheckCircle2 size={13} /> : <ShieldAlert size={13} />}
                            label={log.firma_valida ? "Válida" : "Inválida"}
                          />
                        </TableCell>
                        <TableCell>
                          <Chip
                            size="small"
                            variant="outlined"
                            color={log.procesado ? "success" : "warning"}
                            label={log.procesado ? "Sí" : "No"}
                          />
                        </TableCell>
                        <TableCell align="right">
                          <Tooltip title="Ver payload del webhook">
                            <IconButton
                              size="small"
                              onClick={() =>
                                setJsonInspect({
                                  title: `Webhook #${log.id} (${log.proveedor})`,
                                  payload: {
                                    error: log.error,
                                    headers_resumen: log.headers_resumen,
                                    payload: log.payload,
                                  },
                                })
                              }
                            >
                              <Eye size={15} />
                            </IconButton>
                          </Tooltip>
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </TableContainer>

            {(webhookLogsQuery.data?.total_pages ?? 1) > 1 && (
              <Box sx={{ display: "flex", justifyContent: "center" }}>
                <Pagination
                  count={webhookLogsQuery.data?.total_pages ?? 1}
                  page={logsPage}
                  onChange={(_, p) => setLogsPage(p)}
                />
              </Box>
            )}
          </Box>
        )}
      </Box>

      {/* Modals */}
      <ChannelFormDialog
        key={`${formOpen ? "open" : "closed"}-${editingChannel?.id ?? "new"}`}
        open={formOpen}
        channel={editingChannel}
        departments={departmentsQuery.data ?? []}
        onClose={() => setFormOpen(false)}
        onSaved={invalidateChannels}
      />

      <ChannelWebchatInstallDialog channel={webchatChannel} onClose={() => setWebchatChannel(null)} />
      <ChannelWebhookDialog
        open={Boolean(webhookChannel)}
        channel={webhookChannel}
        onClose={() => setWebhookChannel(null)}
      />

      <ChannelQrDialog
        open={Boolean(qrChannel)}
        channel={qrChannel}
        qrData={qrData}
        loadingQr={qrMutation.isPending}
        onClose={() => {
          setQrChannel(null);
          setQrData(null);
        }}
        onRefreshQr={() => {
          if (qrChannel) qrMutation.mutate(qrChannel);
        }}
        onStatusChanged={invalidateChannels}
      />

      {/* Test result modal */}
      <Dialog open={Boolean(testResult)} onClose={() => setTestResult(null)} maxWidth="sm" fullWidth>
        <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          {testResult?.result.ok ? (
            <CheckCircle2 size={20} color="#16a34a" />
          ) : (
            <XCircle size={20} color="#dc2626" />
          )}
          <span>Resultado de prueba — {testResult?.channel.nombre}</span>
        </DialogTitle>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
          {testResult && (
            <>
              <Alert severity={testResult.result.ok ? "success" : "error"}>
                {testResult.result.detalle}
              </Alert>
              <Box sx={{ display: "flex", gap: 1 }}>
                <Chip size="small" label={`Modo: ${testResult.result.modo}`} />
                <Chip size="small" variant="outlined" label={`Estado: ${testResult.result.estado}`} />
              </Box>
              {testResult.result.datos && Object.keys(testResult.result.datos).length > 0 && (
                <Box
                  component="pre"
                  sx={{
                    p: 1.5,
                    borderRadius: 1.5,
                    bgcolor: "action.hover",
                    fontSize: 12,
                    overflow: "auto",
                    maxHeight: 240,
                    m: 0,
                  }}
                >
                  {JSON.stringify(testResult.result.datos, null, 2)}
                </Box>
              )}
            </>
          )}
        </DialogContent>
        <DialogActions>
          <Button variant="contained" onClick={() => setTestResult(null)}>
            Entendido
          </Button>
        </DialogActions>
      </Dialog>

      {/* Delete confirmation */}
      <Dialog open={Boolean(deleteTarget)} onClose={() => setDeleteTarget(null)} maxWidth="xs" fullWidth>
        <DialogTitle>Eliminar canal</DialogTitle>
        <DialogContent>
          <Typography variant="body2">
            ¿Estás seguro de eliminar el canal <strong>{deleteTarget?.nombre}</strong>? Esta acción no se puede
            deshacer y fallará si existen conversaciones asociadas.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleteTarget(null)} disabled={deleteMutation.isPending}>
            Cancelar
          </Button>
          <Button
            color="error"
            variant="contained"
            disabled={deleteMutation.isPending}
            onClick={() => deleteTarget && deleteMutation.mutate(deleteTarget)}
          >
            {deleteMutation.isPending ? "Eliminando..." : "Eliminar"}
          </Button>
        </DialogActions>
      </Dialog>

      {/* JSON Payload Inspector */}
      <Dialog open={Boolean(jsonInspect)} onClose={() => setJsonInspect(null)} maxWidth="md" fullWidth>
        <DialogTitle>{jsonInspect?.title}</DialogTitle>
        <DialogContent dividers>
          <Box
            component="pre"
            sx={{
              p: 2,
              borderRadius: 1.5,
              bgcolor: "action.hover",
              fontSize: 12,
              overflow: "auto",
              maxHeight: 420,
              m: 0,
            }}
          >
            {JSON.stringify(jsonInspect?.payload, null, 2)}
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setJsonInspect(null)} variant="contained">
            Cerrar
          </Button>
        </DialogActions>
      </Dialog>
    </PermissionGuard>
  );
}
