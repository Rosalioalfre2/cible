"use client";

import { useEffect, useState } from "react";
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
  Tab,
  Tabs,
  TextField,
  Typography,
} from "@mui/material";
import { Clock, KeyRound, MessageSquareText, Save, Settings2 } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import { createChannel, updateChannel } from "../api";
import { channelFormSchema, type ChannelFormValues } from "../schemas";
import {
  CHANNEL_TYPE_META,
  DAY_LABELS,
  DEFAULT_HORARIO,
  parseHorarioAtencion,
  type Channel,
  type ChannelTipo,
  type DayKey,
  type Department,
} from "../types";

interface ChannelFormDialogProps {
  open: boolean;
  channel: Channel | null;
  departments: Department[];
  onClose: () => void;
  onSaved: () => void;
}

const DAY_KEYS: DayKey[] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

export function ChannelFormDialog({
  open,
  channel,
  departments,
  onClose,
  onSaved,
}: ChannelFormDialogProps) {
  const isEdit = Boolean(channel);
  const [tab, setTab] = useState(0);

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ChannelFormValues>({
    resolver: zodResolver(channelFormSchema),
    defaultValues: {
      nombre: "",
      tipo: "whatsapp_cloud",
      activo: true,
      departamento_default: null,
      external_id: "",
      waba_id: "",
      numero_telefono: "",
      nombre_cuenta: "",
      api_base_url: "",
      access_token: "",
      app_secret: "",
      verify_token: "",
      mensaje_bienvenida: "",
      mensaje_fuera_horario: "",
      horario_atencion: structuredClone(DEFAULT_HORARIO),
    },
  });

  useEffect(() => {
    if (!open) return;
    if (channel) {
      reset({
        nombre: channel.nombre,
        tipo: channel.tipo,
        activo: channel.activo ?? true,
        departamento_default: channel.departamento_default ?? null,
        external_id: channel.external_id ?? "",
        waba_id: channel.waba_id ?? "",
        numero_telefono: channel.numero_telefono ?? "",
        nombre_cuenta: channel.nombre_cuenta ?? "",
        api_base_url: channel.api_base_url ?? "",
        access_token: "",
        app_secret: "",
        verify_token: "",
        mensaje_bienvenida: channel.mensaje_bienvenida ?? "",
        mensaje_fuera_horario: channel.mensaje_fuera_horario ?? "",
        horario_atencion: parseHorarioAtencion(channel.horario_atencion),
      });
    } else {
      reset({
        nombre: "",
        tipo: "whatsapp_cloud",
        activo: true,
        departamento_default: null,
        external_id: "",
        waba_id: "",
        numero_telefono: "",
        nombre_cuenta: "",
        api_base_url: "",
        access_token: "",
        app_secret: "",
        verify_token: "",
        mensaje_bienvenida: "",
        mensaje_fuera_horario: "",
        horario_atencion: structuredClone(DEFAULT_HORARIO),
      });
    }
  }, [open, channel, reset]);

  const selectedTipo = useWatch({ control, name: "tipo" });
  const horarioAtencion = useWatch({ control, name: "horario_atencion" });
  const horarioActivo = Boolean(horarioAtencion?.activo);
  const typeMeta = CHANNEL_TYPE_META[selectedTipo];

  const mutation = useMutation({
    mutationFn: async (values: ChannelFormValues) => {
      const basePayload = {
        nombre: values.nombre,
        tipo: values.tipo,
        activo: values.activo,
        departamento_default: values.departamento_default,
        external_id: values.external_id || "",
        waba_id: values.waba_id || "",
        numero_telefono: values.numero_telefono || "",
        nombre_cuenta: values.nombre_cuenta || "",
        api_base_url: values.api_base_url || "",
        mensaje_bienvenida: values.mensaje_bienvenida || "",
        mensaje_fuera_horario: values.mensaje_fuera_horario || "",
        horario_atencion: values.horario_atencion,
      };

      const secretPayload: {
        access_token?: string;
        app_secret?: string;
        verify_token?: string;
      } = {};

      if (values.access_token?.trim()) secretPayload.access_token = values.access_token.trim();
      if (values.app_secret?.trim()) secretPayload.app_secret = values.app_secret.trim();
      if (values.verify_token?.trim()) secretPayload.verify_token = values.verify_token.trim();

      if (channel) {
        return updateChannel(channel.id, { ...basePayload, ...secretPayload });
      }
      return createChannel({ ...basePayload, ...secretPayload });
    },
    onSuccess: () => {
      notifySuccess(isEdit ? "Canal actualizado correctamente." : "Canal creado correctamente.");
      onSaved();
      onClose();
    },
    onError: (err) => {
      notifyError(err, isEdit ? "No se pudo actualizar el canal." : "No se pudo crear el canal.");
    },
  });

  const onSubmit = (values: ChannelFormValues) => {
    mutation.mutate(values);
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle sx={{ pb: 1 }}>
        <Typography variant="h6" component="span" sx={{ fontWeight: 750 }}>
          {isEdit ? `Editar canal: ${channel?.nombre}` : "Nuevo canal de comunicación"}
        </Typography>
      </DialogTitle>

      <Box component="form" onSubmit={handleSubmit(onSubmit)} noValidate>
        <Box sx={{ borderBottom: 1, borderColor: "divider", px: 3 }}>
          <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" scrollButtons="auto">
            <Tab icon={<Settings2 size={15} />} iconPosition="start" label="General" />
            <Tab icon={<KeyRound size={15} />} iconPosition="start" label="Credenciales" />
            <Tab icon={<MessageSquareText size={15} />} iconPosition="start" label="Mensajes automáticos" />
            <Tab icon={<Clock size={15} />} iconPosition="start" label="Horario de atención" />
          </Tabs>
        </Box>

        <DialogContent dividers sx={{ minHeight: 360 }}>
          {tab === 0 && (
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, md: 6 }}>
                <Controller
                  name="nombre"
                  control={control}
                  render={({ field }) => (
                    <TextField
                      {...field}
                      label="Nombre del canal"
                      placeholder="Ej. WhatsApp Atención Ciudadana"
                      fullWidth
                      required
                      error={Boolean(errors.nombre)}
                      helperText={errors.nombre?.message}
                    />
                  )}
                />
              </Grid>

              <Grid size={{ xs: 12, md: 6 }}>
                <Controller
                  name="tipo"
                  control={control}
                  render={({ field }) => (
                    <FormControl fullWidth required error={Boolean(errors.tipo)}>
                      <InputLabel>Tipo de canal</InputLabel>
                      <Select {...field} label="Tipo de canal" disabled={isEdit}>
                        {(Object.keys(CHANNEL_TYPE_META) as ChannelTipo[]).map((k) => (
                          <MenuItem key={k} value={k}>
                            {CHANNEL_TYPE_META[k].label}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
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
                          const val = String(e.target.value);
                          field.onChange(val === "" ? null : Number(val));
                        }}
                      >
                        <MenuItem value="">Sin departamento predeterminado</MenuItem>
                        {departments.map((dep) => (
                          <MenuItem key={dep.id} value={dep.id}>
                            {dep.nombre}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  )}
                />
              </Grid>

              <Grid size={{ xs: 12, md: 6 }} sx={{ display: "flex", alignItems: "center" }}>
                <Controller
                  name="activo"
                  control={control}
                  render={({ field }) => (
                    <FormControlLabel
                      control={
                        <Switch
                          checked={field.value}
                          onChange={(e) => field.onChange(e.target.checked)}
                        />
                      }
                      label={field.value ? "Canal activo (recibe y envía mensajes)" : "Canal inactivo"}
                    />
                  )}
                />
              </Grid>

              <Grid size={{ xs: 12 }}>
                <Divider sx={{ my: 0.5 }} />
              </Grid>

              <Grid size={{ xs: 12, md: 6 }}>
                <Controller
                  name="external_id"
                  control={control}
                  render={({ field }) => (
                    <TextField
                      {...field}
                      label={typeMeta.externalIdLabel}
                      fullWidth
                      error={Boolean(errors.external_id)}
                      helperText={errors.external_id?.message || typeMeta.externalIdHelp}
                    />
                  )}
                />
              </Grid>

              {selectedTipo === "whatsapp_cloud" && (
                <Grid size={{ xs: 12, md: 6 }}>
                  <Controller
                    name="waba_id"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="WABA ID (WhatsApp Business Account)"
                        fullWidth
                        helperText="Necesario para sincronizar plantillas de Meta."
                      />
                    )}
                  />
                </Grid>
              )}

              {(selectedTipo === "whatsapp_cloud" || selectedTipo === "whatsapp_qr") && (
                <Grid size={{ xs: 12, md: 6 }}>
                  <Controller
                    name="numero_telefono"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="Número de teléfono"
                        placeholder="+503 7000-0000"
                        fullWidth
                      />
                    )}
                  />
                </Grid>
              )}

              <Grid size={{ xs: 12, md: 6 }}>
                <Controller
                  name="nombre_cuenta"
                  control={control}
                  render={({ field }) => (
                    <TextField
                      {...field}
                      label="Nombre de cuenta / @usuario"
                      placeholder="Ej. @mi_ong_oficial"
                      fullWidth
                    />
                  )}
                />
              </Grid>

              {!typeMeta.supportsWebchat && !typeMeta.supportsEmail && (
                <Grid size={{ xs: 12 }}>
                  <Controller
                    name="api_base_url"
                    control={control}
                    render={({ field }) => (
                      <TextField
                        {...field}
                        label="URL base de API (opcional)"
                        placeholder={
                          typeMeta.supportsQr
                            ? "Ej. http://evolution:8080 (usa el valor del servidor si se omite)"
                            : typeMeta.supportsTelegram
                              ? "Ej. https://api.telegram.org (valor por defecto si se omite)"
                              : "Ej. https://graph.facebook.com (valor por defecto si se omite)"
                        }
                        fullWidth
                        error={Boolean(errors.api_base_url)}
                        helperText={errors.api_base_url?.message}
                      />
                    )}
                  />
                </Grid>
              )}
            </Grid>
          )}

          {tab === 1 && (
            <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <Alert severity="info">
                Las credenciales se almacenan cifradas con AES en PostgreSQL y nunca vuelven en texto plano.
                {isEdit && " Deja los campos vacíos para conservar las credenciales actuales."}
              </Alert>

              {typeMeta.supportsWebchat ? (
                <Alert severity="success">
                  El canal Chat Web no requiere tokens externos de Meta ni Evolution. Al guardar se genera un
                  token público único para incrustar el widget.
                </Alert>
              ) : typeMeta.supportsEmail ? (
                <Alert severity="info">
                  Las credenciales IMAP/SMTP y OAuth 2.0 (Gmail / Microsoft Graph) se configuran en la pantalla
                  dedicada <strong>Configuración → Canales → Correo</strong>.
                </Alert>
              ) : (
                <Grid container spacing={2}>
                  <Grid size={{ xs: 12 }}>
                    <Controller
                      name="access_token"
                      control={control}
                      render={({ field }) => (
                        <TextField
                          {...field}
                          type="password"
                          label={
                            typeMeta.supportsQr
                              ? "API Key de Evolution API"
                              : typeMeta.supportsTelegram
                                ? "Bot Token de Telegram (@BotFather)"
                                : "Access Token permanente de Meta"
                          }
                          fullWidth
                          placeholder={
                            isEdit && channel?.tiene_access_token
                              ? `Actual: ${channel.access_token_masked}`
                              : typeMeta.supportsTelegram
                                ? "Ej. 123456789:AAH..."
                                : "Ingresa el token de acceso"
                          }
                          helperText={
                            isEdit && channel?.tiene_access_token
                              ? `Configurado (${channel.access_token_masked}). Ingresa un nuevo valor solo si deseas reemplazarlo.`
                              : typeMeta.supportsTelegram
                                ? "Token emitido por @BotFather. Se cifra en reposo y se redacta en logs."
                                : "Token usado para enviar mensajes salientes."
                          }
                        />
                      )}
                    />
                  </Grid>

                  <Grid size={{ xs: 12, md: 6 }}>
                    <Controller
                      name="app_secret"
                      control={control}
                      render={({ field }) => (
                        <TextField
                          {...field}
                          type="password"
                          label={
                            typeMeta.supportsTelegram
                              ? "Secret Token del Webhook (Telegram)"
                              : "App Secret (Firma HMAC-SHA256)"
                          }
                          fullWidth
                          placeholder={
                            isEdit && channel?.tiene_app_secret
                              ? `Actual: ${channel.app_secret_masked}`
                              : typeMeta.supportsTelegram
                                ? "Secreto para X-Telegram-Bot-Api-Secret-Token"
                                : "Secreto para validar X-Hub-Signature-256"
                          }
                          helperText={
                            isEdit && channel?.tiene_app_secret
                              ? `Configurado (${channel.app_secret_masked}).`
                              : typeMeta.supportsTelegram
                                ? "Obligatorio para validar la cabecera X-Telegram-Bot-Api-Secret-Token."
                                : "Obligatorio para validar la autenticidad de webhooks entrantes."
                          }
                        />
                      )}
                    />
                  </Grid>

                  {typeMeta.supportsMeta && (
                    <Grid size={{ xs: 12, md: 6 }}>
                      <Controller
                        name="verify_token"
                        control={control}
                        render={({ field }) => (
                          <TextField
                            {...field}
                            type="password"
                            label="Verify Token (Verificación Webhook Meta)"
                            fullWidth
                            placeholder={
                              isEdit && channel?.tiene_verify_token
                                ? `Actual: ${channel.verify_token_masked}`
                                : "Token personalizado para hub.verify_token"
                            }
                            helperText={
                              isEdit && channel?.tiene_verify_token
                                ? `Configurado (${channel.verify_token_masked}).`
                                : "Debe coincidir con el configurado en Meta for Developers."
                            }
                          />
                        )}
                      />
                    </Grid>
                  )}
                </Grid>
              )}
            </Box>
          )}

          {tab === 2 && (
            <Box sx={{ display: "flex", flexDirection: "column", gap: 2.5 }}>
              <Controller
                name="mensaje_bienvenida"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Mensaje automático de bienvenida"
                    multiline
                    rows={3}
                    fullWidth
                    placeholder="¡Hola! Gracias por escribirnos. En breve una persona de nuestro equipo te atenderá."
                    helperText="Se envía automáticamente al iniciar una nueva conversación si el bot no está pausado."
                  />
                )}
              />

              <Controller
                name="mensaje_fuera_horario"
                control={control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    label="Mensaje automático fuera de horario"
                    multiline
                    rows={3}
                    fullWidth
                    placeholder="En este momento nos encontramos fuera de nuestro horario de atención. Te responderemos a primera hora."
                    helperText="Se envía cuando llega un mensaje fuera del horario laboral configurado (máx. una vez cada 12 horas por conversación)."
                  />
                )}
              />
            </Box>
          )}

          {tab === 3 && (
            <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 2 }}>
                <Controller
                  name="horario_atencion.activo"
                  control={control}
                  render={({ field }) => (
                    <FormControlLabel
                      control={
                        <Switch
                          checked={field.value}
                          onChange={(e) => field.onChange(e.target.checked)}
                        />
                      }
                      label="Activar control de horario de atención"
                    />
                  )}
                />
                <Controller
                  name="horario_atencion.zona_horaria"
                  control={control}
                  render={({ field }) => (
                    <TextField
                      {...field}
                      size="small"
                      label="Zona horaria (IANA)"
                      sx={{ minWidth: 240 }}
                      disabled={!horarioActivo}
                      error={Boolean(errors.horario_atencion?.zona_horaria)}
                      helperText={errors.horario_atencion?.zona_horaria?.message}
                    />
                  )}
                />
              </Box>

              <Divider />

              <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25, opacity: horarioActivo ? 1 : 0.55 }}>
                {DAY_KEYS.map((day) => (
                  <Box
                    key={day}
                    sx={{
                      display: "grid",
                      gridTemplateColumns: { xs: "1fr", sm: "130px 120px 1fr 1fr" },
                      gap: 1.5,
                      alignItems: "center",
                    }}
                  >
                    <Typography variant="body2" sx={{ fontWeight: 600 }}>
                      {DAY_LABELS[day]}
                    </Typography>
                    <Controller
                      name={`horario_atencion.dias.${day}.cerrado`}
                      control={control}
                      render={({ field }) => (
                        <FormControlLabel
                          control={
                            <Switch
                              size="small"
                              disabled={!horarioActivo}
                              checked={!field.value}
                              onChange={(e) => field.onChange(!e.target.checked)}
                            />
                          }
                          label={field.value ? "Cerrado" : "Abierto"}
                        />
                      )}
                    />
                    <Controller
                      name={`horario_atencion.dias.${day}.inicio`}
                      control={control}
                      render={({ field }) => (
                        <TextField
                          {...field}
                          type="time"
                          size="small"
                          label="Inicio"
                          disabled={!horarioActivo || Boolean(horarioAtencion?.dias?.[day]?.cerrado)}
                          slotProps={{ inputLabel: { shrink: true } }}
                        />
                      )}
                    />
                    <Controller
                      name={`horario_atencion.dias.${day}.fin`}
                      control={control}
                      render={({ field }) => (
                        <TextField
                          {...field}
                          type="time"
                          size="small"
                          label="Fin"
                          disabled={!horarioActivo || Boolean(horarioAtencion?.dias?.[day]?.cerrado)}
                          slotProps={{ inputLabel: { shrink: true } }}
                        />
                      )}
                    />
                  </Box>
                ))}
              </Box>
            </Box>
          )}
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </Button>
          <Button
            type="submit"
            variant="contained"
            disabled={mutation.isPending}
            startIcon={mutation.isPending ? <CircularProgress size={16} color="inherit" /> : <Save size={16} />}
          >
            {isEdit ? "Guardar cambios" : "Crear canal"}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
}
