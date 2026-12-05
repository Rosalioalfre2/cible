"use client";

import { useEffect } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  FormControlLabel,
  Grid,
  InputLabel,
  MenuItem,
  Select,
  Switch,
  TextField,
  Typography,
} from "@mui/material";
import { Mail, Save } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import { createEmailAccount, updateEmailAccount } from "../api";
import { emailAccountFormSchema, type EmailAccountFormValues } from "../schemas";
import {
  EMAIL_PROVIDER_META,
  type Department,
  type EmailAccount,
  type EmailProveedor,
} from "../types";

interface EmailAccountFormDialogProps {
  open: boolean;
  account: EmailAccount | null;
  departments: Department[];
  onClose: () => void;
  onSaved: () => void;
}

const DEFAULT_VALUES: EmailAccountFormValues = {
  nombre_canal: "",
  departamento_default: null,
  proveedor: "imap_smtp",
  direccion_correo: "",
  nombre_remitente: "",
  imap_host: "",
  imap_port: 993,
  imap_use_ssl: true,
  smtp_host: "",
  smtp_port: 587,
  smtp_use_tls: true,
  smtp_use_ssl: false,
  usuario: "",
  password: "",
  oauth_client_id: "",
  oauth_client_secret: "",
  oauth_scopes: "",
  oauth_tenant_id: "common",
  carpeta: "INBOX",
  limite_diario: 500,
  firma_texto: "",
  firma_html: "",
  activo: true,
};

export function EmailAccountFormDialog({
  open,
  account,
  departments,
  onClose,
  onSaved,
}: EmailAccountFormDialogProps) {
  const isEdit = Boolean(account);

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<EmailAccountFormValues>({
    resolver: zodResolver(emailAccountFormSchema),
    defaultValues: DEFAULT_VALUES,
  });

  useEffect(() => {
    if (!open) return;
    if (account) {
      reset({
        nombre_canal: account.canal_nombre || account.direccion_correo,
        departamento_default: account.departamento_default_id ?? null,
        proveedor: account.proveedor ?? "imap_smtp",
        direccion_correo: account.direccion_correo,
        nombre_remitente: account.nombre_remitente ?? "",
        imap_host: account.imap_host ?? "",
        imap_port: account.imap_port ?? 993,
        imap_use_ssl: account.imap_use_ssl ?? true,
        smtp_host: account.smtp_host ?? "",
        smtp_port: account.smtp_port ?? 587,
        smtp_use_tls: account.smtp_use_tls ?? true,
        smtp_use_ssl: account.smtp_use_ssl ?? false,
        usuario: account.usuario ?? "",
        password: "",
        oauth_client_id: account.oauth_client_id ?? "",
        oauth_client_secret: "",
        oauth_scopes: account.oauth_scopes ?? "",
        oauth_tenant_id: account.oauth_tenant_id || "common",
        carpeta: account.carpeta || "INBOX",
        limite_diario: account.limite_diario ?? 500,
        firma_texto: account.firma_texto ?? "",
        firma_html: account.firma_html ?? "",
        activo: account.activo ?? true,
      });
    } else {
      reset(DEFAULT_VALUES);
    }
  }, [open, account, reset]);

  const proveedor = useWatch({ control, name: "proveedor" });
  const isOAuth = EMAIL_PROVIDER_META[proveedor].isOAuth;

  const mutation = useMutation({
    mutationFn: async (values: EmailAccountFormValues) => {
      const payload = {
        nombre_canal: values.nombre_canal,
        departamento_default: values.departamento_default,
        proveedor: values.proveedor,
        direccion_correo: values.direccion_correo,
        nombre_remitente: values.nombre_remitente || "",
        imap_host: values.imap_host || "",
        imap_port: values.imap_port,
        imap_use_ssl: values.imap_use_ssl,
        smtp_host: values.smtp_host || "",
        smtp_port: values.smtp_port,
        smtp_use_tls: values.smtp_use_tls,
        smtp_use_ssl: values.smtp_use_ssl,
        usuario: values.usuario || "",
        oauth_client_id: values.oauth_client_id || "",
        oauth_scopes: values.oauth_scopes || "",
        oauth_tenant_id: values.oauth_tenant_id || "common",
        carpeta: values.carpeta || "INBOX",
        limite_diario: values.limite_diario,
        firma_texto: values.firma_texto || "",
        firma_html: values.firma_html || "",
        activo: values.activo,
        ...(values.password?.trim() ? { password: values.password.trim() } : {}),
        ...(values.oauth_client_secret?.trim()
          ? { oauth_client_secret: values.oauth_client_secret.trim() }
          : {}),
      };

      if (account) {
        return updateEmailAccount(account.id, payload);
      }
      return createEmailAccount(payload);
    },
    onSuccess: () => {
      notifySuccess(
        isEdit ? "Cuenta de correo actualizada." : "Cuenta de correo creada correctamente.",
      );
      onSaved();
      onClose();
    },
    onError: (err) => {
      notifyError(err, "No se pudo guardar la cuenta de correo.");
    },
  });

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <Mail size={20} />
        <Typography variant="h6" component="span" sx={{ fontWeight: 750 }}>
          {isEdit ? `Editar cuenta: ${account?.direccion_correo}` : "Nueva cuenta de correo"}
        </Typography>
      </DialogTitle>

      <Box component="form" onSubmit={handleSubmit((v) => mutation.mutate(v))} noValidate>
        <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Alert severity="info">
            Las contraseñas y tokens OAuth se cifran con AES-256 en PostgreSQL y nunca se exponen en la API ni en logs.
          </Alert>

          <Grid container spacing={2}>
            <Grid size={{ xs: 12, md: 6 }}>
              <Controller
                name="nombre_canal"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Nombre del buzón / canal"
                    placeholder="Ej. Correo Alianzas y Donantes"
                    fullWidth
                    required
                    error={Boolean(errors.nombre_canal)}
                    helperText={errors.nombre_canal?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Controller
                name="proveedor"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth required>
                    <InputLabel>Proveedor</InputLabel>
                    <Select {...field} label="Proveedor">
                      {(Object.keys(EMAIL_PROVIDER_META) as EmailProveedor[]).map((key) => (
                        <MenuItem key={key} value={key}>
                          {EMAIL_PROVIDER_META[key].label}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Controller
                name="direccion_correo"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Dirección de correo"
                    placeholder="contacto@mi-ong.org"
                    fullWidth
                    required
                    error={Boolean(errors.direccion_correo)}
                    helperText={errors.direccion_correo?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Controller
                name="nombre_remitente"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Nombre visible del remitente"
                    placeholder="Ej. Atención ONG"
                    fullWidth
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12, md: 6 }}>
              <Controller
                name="departamento_default"
                control={control}
                render={({ field }) => (
                  <FormControl fullWidth>
                    <InputLabel>Área / Departamento por defecto</InputLabel>
                    <Select
                      label="Área / Departamento por defecto"
                      value={field.value ?? ""}
                      onChange={(e) => {
                        const raw = String(e.target.value);
                        field.onChange(raw === "" ? null : Number(raw));
                      }}
                    >
                      <MenuItem value="">Sin área predeterminada</MenuItem>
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

            <Grid size={{ xs: 6, md: 3 }}>
              <Controller
                name="carpeta"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Carpeta entrada"
                    fullWidth
                    error={Boolean(errors.carpeta)}
                    helperText={errors.carpeta?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 6, md: 3 }}>
              <Controller
                name="limite_diario"
                control={control}
                render={({ field }) => (
                  <TextField
                    type="number"
                    label="Límite diario"
                    fullWidth
                    value={field.value}
                    onChange={(e) => field.onChange(Number(e.target.value || 0))}
                    error={Boolean(errors.limite_diario)}
                    helperText={errors.limite_diario?.message}
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12 }}>
              <Divider />
            </Grid>

            {!isOAuth ? (
              <>
                <Grid size={{ xs: 12, md: 6 }}>
                  <Controller
                    name="imap_host"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="Servidor IMAP (host)"
                        placeholder="imap.tudominio.org"
                        fullWidth
                      />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 6, md: 3 }}>
                  <Controller
                    name="imap_port"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        type="number"
                        label="Puerto IMAP"
                        fullWidth
                        value={field.value}
                        onChange={(e) => field.onChange(Number(e.target.value || 993))}
                      />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 6, md: 3 }} sx={{ display: "flex", alignItems: "center" }}>
                  <Controller
                    name="imap_use_ssl"
                    control={control}
                    render={({ field }) => (
                      <FormControlLabel
                        control={<Switch checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />}
                        label="IMAP SSL"
                      />
                    )}
                  />
                </Grid>

                <Grid size={{ xs: 12, md: 6 }}>
                  <Controller
                    name="smtp_host"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="Servidor SMTP (host)"
                        placeholder="smtp.tudominio.org"
                        fullWidth
                      />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 6, md: 3 }}>
                  <Controller
                    name="smtp_port"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        type="number"
                        label="Puerto SMTP"
                        fullWidth
                        value={field.value}
                        onChange={(e) => field.onChange(Number(e.target.value || 587))}
                      />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 6, md: 3 }} sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                  <Controller
                    name="smtp_use_tls"
                    control={control}
                    render={({ field }) => (
                      <FormControlLabel
                        control={<Switch size="small" checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />}
                        label="TLS"
                      />
                    )}
                  />
                  <Controller
                    name="smtp_use_ssl"
                    control={control}
                    render={({ field }) => (
                      <FormControlLabel
                        control={<Switch size="small" checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />}
                        label="SSL"
                      />
                    )}
                  />
                </Grid>

                <Grid size={{ xs: 12, md: 6 }}>
                  <Controller
                    name="usuario"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="Usuario IMAP / SMTP"
                        placeholder="Dejar vacío para usar la dirección de correo"
                        fullWidth
                      />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 12, md: 6 }}>
                  <Controller
                    name="password"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        type="password"
                        label="Contraseña / App Password"
                        fullWidth
                        placeholder={
                          isEdit && account?.tiene_password
                            ? `Actual: ${account.password_masked}`
                            : "Ingresa la contraseña cifrada"
                        }
                        helperText={
                          isEdit && account?.tiene_password
                            ? "Déjalo vacío para conservar la contraseña actual."
                            : "Se almacena cifrada en PostgreSQL."
                        }
                      />
                    )}
                  />
                </Grid>
              </>
            ) : (
              <>
                <Grid size={{ xs: 12, md: 6 }}>
                  <Controller
                    name="oauth_client_id"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="OAuth Client ID"
                        fullWidth
                        helperText={
                          proveedor === "gmail"
                            ? "ID de cliente de Google Cloud Console."
                            : "Application (client) ID de Microsoft Entra ID."
                        }
                      />
                    )}
                  />
                </Grid>
                <Grid size={{ xs: 12, md: 6 }}>
                  <Controller
                    name="oauth_client_secret"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        type="password"
                        label="OAuth Client Secret"
                        fullWidth
                        placeholder={
                          isEdit && account?.tiene_oauth_client_secret
                            ? `Actual: ${account.oauth_client_secret_masked}`
                            : "Secreto de aplicación OAuth"
                        }
                      />
                    )}
                  />
                </Grid>
                {proveedor === "graph" && (
                  <Grid size={{ xs: 12, md: 6 }}>
                    <Controller
                      name="oauth_tenant_id"
                      control={control}
                      render={({ field }) => (
                        <TextField
                          {...field}
                          label="Tenant ID (Microsoft Entra)"
                          placeholder="common"
                          fullWidth
                        />
                      )}
                    />
                  </Grid>
                )}
                <Grid size={{ xs: 12, md: proveedor === "graph" ? 6 : 12 }}>
                  <Controller
                    name="oauth_scopes"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="Alcances OAuth mínimos (opcional)"
                        placeholder={
                          proveedor === "gmail"
                            ? "https://www.googleapis.com/auth/gmail.modify"
                            : "offline_access https://graph.microsoft.com/Mail.Read https://graph.microsoft.com/Mail.Send"
                        }
                        fullWidth
                      />
                    )}
                  />
                </Grid>
              </>
            )}

            <Grid size={{ xs: 12 }}>
              <Divider />
            </Grid>

            <Grid size={{ xs: 12 }}>
              <Controller
                name="firma_texto"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Firma institucional (texto plano)"
                    multiline
                    rows={3}
                    fullWidth
                    placeholder="Atentamente,\nEquipo de Comunicación ONG"
                  />
                )}
              />
            </Grid>

            <Grid size={{ xs: 12 }}>
              <Controller
                name="activo"
                control={control}
                render={({ field }) => (
                  <FormControlLabel
                    control={<Switch checked={field.value} onChange={(e) => field.onChange(e.target.checked)} />}
                    label={field.value ? "Cuenta activa (sincroniza y permite respuestas)" : "Cuenta pausada"}
                  />
                )}
              />
            </Grid>
          </Grid>
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 1.75 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button
            type="submit"
            variant="contained"
            disabled={mutation.isPending}
            startIcon={mutation.isPending ? <CircularProgress size={16} color="inherit" /> : <Save size={16} />}
          >
            {isEdit ? "Guardar cambios" : "Crear cuenta"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
