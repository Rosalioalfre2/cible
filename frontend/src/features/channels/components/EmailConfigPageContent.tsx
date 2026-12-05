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
  Grid,
  IconButton,
  Paper,
  Skeleton,
  Tab,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  ArrowLeft,
  CheckCircle2,
  ExternalLink,
  FileText,
  KeyRound,
  Mail,
  Pencil,
  PlugZap,
  Plus,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDateTime } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import {
  completeEmailOAuth,
  deleteEmailAccount,
  deleteEmailTemplate,
  fetchDepartments,
  fetchEmailAccounts,
  fetchEmailTemplates,
  startEmailOAuth,
  syncEmailAccountApi,
  testEmailAccount,
} from "../api";
import {
  EMAIL_PROVIDER_META,
  EMAIL_STATUS_META,
  type EmailAccount,
  type EmailOAuthStartResponse,
  type EmailTemplate,
} from "../types";
import { EmailAccountFormDialog } from "./EmailAccountFormDialog";
import { EmailTemplateDialog } from "./EmailTemplateDialog";

export function EmailConfigPageContent() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canManage = hasPermission(PERMISOS.canales.correo.gestionar);

  const [tab, setTab] = useState(0);

  const [accountDialogOpen, setAccountDialogOpen] = useState(false);
  const [editingAccount, setEditingAccount] = useState<EmailAccount | null>(null);
  const [deleteAccountTarget, setDeleteAccountTarget] = useState<EmailAccount | null>(null);

  const [templateDialogOpen, setTemplateDialogOpen] = useState(false);
  const [editingTemplate, setEditingTemplate] = useState<EmailTemplate | null>(null);
  const [deleteTemplateTarget, setDeleteTemplateTarget] = useState<EmailTemplate | null>(null);

  const [oauthAccount, setOauthAccount] = useState<EmailAccount | null>(null);
  const [oauthStartData, setOauthStartData] = useState<EmailOAuthStartResponse | null>(null);
  const [oauthCode, setOauthCode] = useState("");

  const [testingId, setTestingId] = useState<number | null>(null);
  const [syncingId, setSyncingId] = useState<number | null>(null);

  const accountsQuery = useQuery({
    queryKey: ["channels", "email-accounts"],
    queryFn: () => fetchEmailAccounts({ page_size: 50 }),
  });

  const templatesQuery = useQuery({
    queryKey: ["channels", "email-templates"],
    queryFn: () => fetchEmailTemplates({ page_size: 50 }),
  });

  const departmentsQuery = useQuery({
    queryKey: ["core", "departamentos"],
    queryFn: fetchDepartments,
  });

  const invalidateAll = () => {
    queryClient.invalidateQueries({ queryKey: ["channels"] });
  };

  const testMutation = useMutation({
    mutationFn: async (acc: EmailAccount) => {
      setTestingId(acc.id);
      return testEmailAccount(acc.id);
    },
    onSuccess: (res) => {
      invalidateAll();
      if (res.ok) {
        notifySuccess(res.detalle || "Conexión verificada correctamente sin guardar mensajes.");
      } else {
        notifyError({ detail: res.detalle }, "La prueba de conexión devolvió errores.");
      }
    },
    onError: (err) => {
      notifyError(err, "Error al probar la conexión de correo.");
      invalidateAll();
    },
    onSettled: () => setTestingId(null),
  });

  const syncMutation = useMutation({
    mutationFn: async (acc: EmailAccount) => {
      setSyncingId(acc.id);
      return syncEmailAccountApi(acc.id);
    },
    onSuccess: (res) => {
      invalidateAll();
      notifySuccess(
        `Sincronización completada: ${res.ingested ?? 0} nuevos, ${res.duplicates ?? 0} duplicados, ${res.ignored ?? 0} ignorados.`,
      );
    },
    onError: (err) => {
      notifyError(err, "No se pudo sincronizar el buzón de correo.");
      invalidateAll();
    },
    onSettled: () => setSyncingId(null),
  });

  const deleteAccountMutation = useMutation({
    mutationFn: (acc: EmailAccount) => deleteEmailAccount(acc.id),
    onSuccess: () => {
      notifySuccess("Cuenta de correo eliminada.");
      setDeleteAccountTarget(null);
      invalidateAll();
    },
    onError: (err) => notifyError(err, "No se pudo eliminar la cuenta de correo."),
  });

  const deleteTemplateMutation = useMutation({
    mutationFn: (tpl: EmailTemplate) => deleteEmailTemplate(tpl.id),
    onSuccess: () => {
      notifySuccess("Plantilla de correo eliminada.");
      setDeleteTemplateTarget(null);
      invalidateAll();
    },
    onError: (err) => notifyError(err, "No se pudo eliminar la plantilla."),
  });

  const oauthStartMutation = useMutation({
    mutationFn: (acc: EmailAccount) => startEmailOAuth(acc.id),
    onSuccess: (data) => {
      setOauthStartData(data);
    },
    onError: (err) => notifyError(err, "No se pudo iniciar el flujo OAuth 2.0."),
  });

  const oauthCompleteMutation = useMutation({
    mutationFn: async () => {
      if (!oauthAccount || !oauthStartData) throw new Error("Sin flujo OAuth activo.");
      return completeEmailOAuth(oauthAccount.id, {
        code: oauthCode.trim(),
        state: oauthStartData.state,
      });
    },
    onSuccess: () => {
      notifySuccess("Autorización OAuth completada y tokens cifrados correctamente.");
      setOauthAccount(null);
      setOauthStartData(null);
      setOauthCode("");
      invalidateAll();
    },
    onError: (err) => notifyError(err, "No se pudo completar el intercambio OAuth."),
  });

  const handleOpenOAuth = (acc: EmailAccount) => {
    setOauthAccount(acc);
    setOauthStartData(null);
    setOauthCode("");
    oauthStartMutation.mutate(acc);
  };

  const accounts = accountsQuery.data?.results ?? [];
  const templates = templatesQuery.data?.results ?? [];
  const departments = departmentsQuery.data ?? [];

  return (
    <PermissionGuard permission={PERMISOS.canales.correo.ver}>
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
                bgcolor: "#ea580c",
                color: "#fff",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <Mail size={22} />
            </Box>
            <Box>
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                Configuración → Canales → Correo Electrónico
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Conecta buzones IMAP/SMTP, Google Gmail o Microsoft Graph con OAuth cifrado, hilos, adjuntos, List-Unsubscribe y plantillas por área.
              </Typography>
            </Box>
          </Box>

          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            <Button
              component={Link}
              href="/configuracion/canales"
              variant="outlined"
              startIcon={<ArrowLeft size={16} />}
            >
              Volver a Canales
            </Button>
            <Button variant="outlined" startIcon={<RefreshCw size={16} />} onClick={invalidateAll}>
              Actualizar
            </Button>
            {canManage && tab === 0 && (
              <Button
                variant="contained"
                startIcon={<Plus size={16} />}
                onClick={() => {
                  setEditingAccount(null);
                  setAccountDialogOpen(true);
                }}
              >
                Nueva cuenta
              </Button>
            )}
            {canManage && tab === 1 && (
              <Button
                variant="contained"
                startIcon={<Plus size={16} />}
                onClick={() => {
                  setEditingTemplate(null);
                  setTemplateDialogOpen(true);
                }}
              >
                Nueva plantilla
              </Button>
            )}
          </Box>
        </Box>

        {/* Tabs */}
        <Paper variant="outlined" sx={{ px: 2 }}>
          <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" scrollButtons="auto">
            <Tab
              icon={<Mail size={15} />}
              iconPosition="start"
              label={`Cuentas de correo (${accountsQuery.data?.count ?? 0})`}
            />
            <Tab
              icon={<FileText size={15} />}
              iconPosition="start"
              label={`Plantillas y firmas (${templatesQuery.data?.count ?? 0})`}
            />
          </Tabs>
        </Paper>

        {/* TAB 0: CUENTAS */}
        {tab === 0 && (
          <Box>
            {accountsQuery.isLoading ? (
              <Grid container spacing={2}>
                {[1, 2, 3].map((i) => (
                  <Grid key={i} size={{ xs: 12, md: 6, lg: 4 }}>
                    <Skeleton variant="rounded" height={230} />
                  </Grid>
                ))}
              </Grid>
            ) : accountsQuery.isError ? (
              <Alert severity="error">No se pudieron cargar las cuentas de correo configuradas.</Alert>
            ) : accounts.length === 0 ? (
              <Paper variant="outlined" sx={{ p: 5, textAlign: "center" }}>
                <Typography variant="h6" sx={{ fontWeight: 700, mb: 0.75 }}>
                  Aún no hay cuentas de correo conectadas
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Registra tu primer buzón IMAP/SMTP, Gmail o Microsoft Graph para recibir y responder correos desde la bandeja omnicanal.
                </Typography>
                {canManage && (
                  <Button
                    variant="contained"
                    startIcon={<Plus size={16} />}
                    onClick={() => {
                      setEditingAccount(null);
                      setAccountDialogOpen(true);
                    }}
                  >
                    Conectar cuenta de correo
                  </Button>
                )}
              </Paper>
            ) : (
              <Grid container spacing={2}>
                {accounts.map((acc) => {
                  const provMeta = EMAIL_PROVIDER_META[acc.proveedor ?? "imap_smtp"];
                  const statusMeta = EMAIL_STATUS_META[acc.estado ?? "desconectado"];
                  return (
                    <Grid key={acc.id} size={{ xs: 12, md: 6, lg: 4 }}>
                      <Card variant="outlined" sx={{ height: "100%", display: "flex", flexDirection: "column" }}>
                        <CardContent sx={{ flex: 1, display: "flex", flexDirection: "column", gap: 1.25 }}>
                          <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 1 }}>
                            <Box sx={{ minWidth: 0 }}>
                              <Typography variant="subtitle1" noWrap sx={{ fontWeight: 750 }}>
                                {acc.canal_nombre || acc.direccion_correo}
                              </Typography>
                              <Typography variant="caption" color="text.secondary" noWrap sx={{ display: "block" }}>
                                {acc.direccion_correo}
                              </Typography>
                            </Box>
                            <Chip size="small" color={statusMeta.color} label={statusMeta.label} />
                          </Box>

                          <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
                            <Chip
                              size="small"
                              variant="outlined"
                              label={provMeta.shortLabel}
                              sx={{ borderColor: provMeta.color, color: provMeta.color }}
                            />
                            <Chip size="small" variant="outlined" label={`Carpeta: ${acc.carpeta || "INBOX"}`} />
                            <Chip
                              size="small"
                              variant="outlined"
                              label={`Hoy: ${acc.enviados_hoy}/${acc.limite_diario ?? 500}`}
                            />
                          </Box>

                          <Divider />

                          <Box sx={{ display: "flex", flexDirection: "column", gap: 0.4 }}>
                            {!provMeta.isOAuth ? (
                              <>
                                <Typography variant="caption" color="text.secondary">
                                  IMAP: <strong>{acc.imap_host || "—"}:{acc.imap_port ?? 993}</strong> · UID: {acc.last_uid ?? 0}
                                </Typography>
                                <Typography variant="caption" color="text.secondary">
                                  SMTP: <strong>{acc.smtp_host || "—"}:{acc.smtp_port ?? 587}</strong>
                                </Typography>
                              </>
                            ) : (
                              <Typography variant="caption" color="text.secondary">
                                OAuth 2.0: <strong>{acc.tiene_oauth_tokens ? "Tokens cifrados activos" : "Pendiente de autorización"}</strong>
                              </Typography>
                            )}
                            <Typography variant="caption" color="text.secondary">
                              Última sincronización: <strong>{formatDateTime(acc.ultimo_sync_en)}</strong>
                            </Typography>
                            {acc.departamento_default_nombre && (
                              <Typography variant="caption" color="text.secondary">
                                Área: <strong>{acc.departamento_default_nombre}</strong>
                              </Typography>
                            )}
                          </Box>

                          {acc.ultimo_error && (
                            <Alert severity="error" sx={{ py: 0.25, px: 1 }}>
                              <Typography variant="caption">{acc.ultimo_error}</Typography>
                            </Alert>
                          )}
                        </CardContent>

                        {canManage && (
                          <CardActions sx={{ px: 2, pb: 1.5, pt: 0, flexWrap: "wrap", gap: 0.5 }}>
                            <Button
                              size="small"
                              variant="outlined"
                              startIcon={
                                testingId === acc.id ? <CircularProgress size={13} /> : <PlugZap size={14} />
                              }
                              disabled={testingId === acc.id}
                              onClick={() => testMutation.mutate(acc)}
                            >
                              Probar conexión
                            </Button>
                            <Button
                              size="small"
                              variant="outlined"
                              startIcon={
                                syncingId === acc.id ? <CircularProgress size={13} /> : <RefreshCw size={14} />
                              }
                              disabled={syncingId === acc.id}
                              onClick={() => syncMutation.mutate(acc)}
                            >
                              Sincronizar
                            </Button>
                            {provMeta.isOAuth && (
                              <Button
                                size="small"
                                variant="outlined"
                                color="secondary"
                                startIcon={<KeyRound size={14} />}
                                onClick={() => handleOpenOAuth(acc)}
                              >
                                OAuth
                              </Button>
                            )}
                            <Box sx={{ flex: 1 }} />
                            <Tooltip title="Editar cuenta">
                              <IconButton
                                size="small"
                                onClick={() => {
                                  setEditingAccount(acc);
                                  setAccountDialogOpen(true);
                                }}
                              >
                                <Pencil size={15} />
                              </IconButton>
                            </Tooltip>
                            <Tooltip title="Eliminar cuenta">
                              <IconButton
                                size="small"
                                color="error"
                                onClick={() => setDeleteAccountTarget(acc)}
                              >
                                <Trash2 size={15} />
                              </IconButton>
                            </Tooltip>
                          </CardActions>
                        )}
                      </Card>
                    </Grid>
                  );
                })}
              </Grid>
            )}
          </Box>
        )}

        {/* TAB 1: PLANTILLAS */}
        {tab === 1 && (
          <Box>
            {templatesQuery.isLoading ? (
              <Grid container spacing={2}>
                {[1, 2].map((i) => (
                  <Grid key={i} size={{ xs: 12, md: 6 }}>
                    <Skeleton variant="rounded" height={180} />
                  </Grid>
                ))}
              </Grid>
            ) : templatesQuery.isError ? (
              <Alert severity="error">No se pudieron cargar las plantillas de correo.</Alert>
            ) : templates.length === 0 ? (
              <Paper variant="outlined" sx={{ p: 5, textAlign: "center" }}>
                <Typography variant="h6" sx={{ fontWeight: 700, mb: 0.75 }}>
                  Sin plantillas de correo configuradas
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                  Crea plantillas reutilizables con variables como <code>{"{{nombre}}"}</code> y firmas por área para agilizar respuestas en la bandeja.
                </Typography>
                {canManage && (
                  <Button
                    variant="contained"
                    startIcon={<Plus size={16} />}
                    onClick={() => {
                      setEditingTemplate(null);
                      setTemplateDialogOpen(true);
                    }}
                  >
                    Crear primera plantilla
                  </Button>
                )}
              </Paper>
            ) : (
              <Grid container spacing={2}>
                {templates.map((tpl) => {
                  const vars = Array.isArray(tpl.variables) ? (tpl.variables as string[]) : [];
                  return (
                    <Grid key={tpl.id} size={{ xs: 12, md: 6 }}>
                      <Card variant="outlined" sx={{ height: "100%", display: "flex", flexDirection: "column" }}>
                        <CardContent sx={{ flex: 1, display: "flex", flexDirection: "column", gap: 1 }}>
                          <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 1 }}>
                            <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                              {tpl.nombre}
                            </Typography>
                            <Chip
                              size="small"
                              color={tpl.activo ? "success" : "default"}
                              label={tpl.activo ? "Activa" : "Inactiva"}
                            />
                          </Box>
                          <Typography variant="body2" color="text.secondary">
                            Asunto: <strong>{tpl.asunto}</strong>
                          </Typography>
                          <Typography
                            variant="body2"
                            sx={{
                              whiteSpace: "pre-wrap",
                              bgcolor: "action.hover",
                              p: 1.25,
                              borderRadius: 1.5,
                              fontSize: 12.5,
                              maxHeight: 110,
                              overflow: "hidden",
                            }}
                          >
                            {tpl.cuerpo_texto}
                          </Typography>
                          <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap", alignItems: "center" }}>
                            {tpl.departamento_nombre && (
                              <Chip size="small" variant="outlined" label={`Área: ${tpl.departamento_nombre}`} />
                            )}
                            {vars.map((v) => (
                              <Chip
                                key={v}
                                size="small"
                                label={`{{${v}}}`}
                                sx={{ fontFamily: "monospace", fontSize: 11 }}
                              />
                            ))}
                          </Box>
                          <Typography variant="caption" color="text.secondary">
                            Actualizada: {formatDateTime(tpl.actualizado_en)}
                          </Typography>
                        </CardContent>
                        {canManage && (
                          <CardActions sx={{ px: 2, pb: 1.5, pt: 0, justifyContent: "flex-end" }}>
                            <Button
                              size="small"
                              startIcon={<Pencil size={14} />}
                              onClick={() => {
                                setEditingTemplate(tpl);
                                setTemplateDialogOpen(true);
                              }}
                            >
                              Editar
                            </Button>
                            <Button
                              size="small"
                              color="error"
                              startIcon={<Trash2 size={14} />}
                              onClick={() => setDeleteTemplateTarget(tpl)}
                            >
                              Eliminar
                            </Button>
                          </CardActions>
                        )}
                      </Card>
                    </Grid>
                  );
                })}
              </Grid>
            )}
          </Box>
        )}

        {/* Dialogs */}
        <EmailAccountFormDialog
          open={accountDialogOpen}
          account={editingAccount}
          departments={departments}
          onClose={() => setAccountDialogOpen(false)}
          onSaved={invalidateAll}
        />

        <EmailTemplateDialog
          open={templateDialogOpen}
          template={editingTemplate}
          departments={departments}
          onClose={() => setTemplateDialogOpen(false)}
          onSaved={invalidateAll}
        />

        {/* OAuth Dialog */}
        <Dialog open={Boolean(oauthAccount)} onClose={() => setOauthAccount(null)} maxWidth="sm" fullWidth>
          <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
            <KeyRound size={20} />
            <span>Autorización OAuth 2.0 — {oauthAccount?.direccion_correo}</span>
          </DialogTitle>
          <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            {oauthStartMutation.isPending ? (
              <Skeleton variant="rounded" height={110} />
            ) : oauthStartData ? (
              <>
                <Alert severity="info">
                  1. Abre el enlace de autorización con alcances mínimos (<code>{oauthStartData.scopes}</code>).
                  <br />
                  2. Pega el código devuelto por el proveedor para almacenar los tokens cifrados.
                </Alert>
                <Button
                  component="a"
                  href={oauthStartData.authorization_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  variant="outlined"
                  endIcon={<ExternalLink size={15} />}
                >
                  Abrir autorización en proveedor
                </Button>
                <TextField
                  label="Código de autorización (code)"
                  value={oauthCode}
                  onChange={(e) => setOauthCode(e.target.value)}
                  placeholder="Pega aquí el parámetro code del callback"
                  fullWidth
                />
              </>
            ) : (
              <Alert severity="warning">
                Verifica que <code>OAuth Client ID</code> esté configurado en la cuenta antes de autorizar.
              </Alert>
            )}
          </DialogContent>
          <DialogActions sx={{ px: 3, py: 1.5 }}>
            <Button onClick={() => setOauthAccount(null)}>Cerrar</Button>
            <Button
              variant="contained"
              disabled={!oauthStartData || !oauthCode.trim() || oauthCompleteMutation.isPending}
              startIcon={
                oauthCompleteMutation.isPending ? <CircularProgress size={15} color="inherit" /> : <CheckCircle2 size={15} />
              }
              onClick={() => oauthCompleteMutation.mutate()}
            >
              Completar OAuth
            </Button>
          </DialogActions>
        </Dialog>

        {/* Delete Account Confirm */}
        <Dialog open={Boolean(deleteAccountTarget)} onClose={() => setDeleteAccountTarget(null)} maxWidth="xs" fullWidth>
          <DialogTitle>Eliminar cuenta de correo</DialogTitle>
          <DialogContent>
            <Typography variant="body2">
              ¿Deseas eliminar la cuenta <strong>{deleteAccountTarget?.direccion_correo}</strong>? El historial de conversaciones previas se conservará en la bandeja.
            </Typography>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setDeleteAccountTarget(null)}>Cancelar</Button>
            <Button
              color="error"
              variant="contained"
              disabled={deleteAccountMutation.isPending}
              onClick={() => deleteAccountTarget && deleteAccountMutation.mutate(deleteAccountTarget)}
            >
              Eliminar
            </Button>
          </DialogActions>
        </Dialog>

        {/* Delete Template Confirm */}
        <Dialog open={Boolean(deleteTemplateTarget)} onClose={() => setDeleteTemplateTarget(null)} maxWidth="xs" fullWidth>
          <DialogTitle>Eliminar plantilla</DialogTitle>
          <DialogContent>
            <Typography variant="body2">
              ¿Deseas eliminar la plantilla <strong>{deleteTemplateTarget?.nombre}</strong>?
            </Typography>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setDeleteTemplateTarget(null)}>Cancelar</Button>
            <Button
              color="error"
              variant="contained"
              disabled={deleteTemplateMutation.isPending}
              onClick={() => deleteTemplateTarget && deleteTemplateMutation.mutate(deleteTemplateTarget)}
            >
              Eliminar
            </Button>
          </DialogActions>
        </Dialog>
      </Box>
    </PermissionGuard>
  );
}
