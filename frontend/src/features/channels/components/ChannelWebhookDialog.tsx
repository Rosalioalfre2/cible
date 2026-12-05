"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  Skeleton,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { Copy, Send, Webhook } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import { fetchChannelWebhookInfo, registerTelegramWebhook } from "../api";
import type { Channel } from "../types";

interface ChannelWebhookDialogProps {
  open: boolean;
  channel: Channel | null;
  onClose: () => void;
}

export function ChannelWebhookDialog({ open, channel, onClose }: ChannelWebhookDialogProps) {
  const queryClient = useQueryClient();
  const { data, isLoading, isError } = useQuery({
    queryKey: ["channels", "webhook-info", channel?.id],
    queryFn: () => fetchChannelWebhookInfo(channel!.id),
    enabled: open && Boolean(channel),
  });

  const registerTelegramMutation = useMutation({
    mutationFn: () => registerTelegramWebhook(channel!.id),
    onSuccess: (res) => {
      notifySuccess(
        res.description ||
          (res.captured
            ? "setWebhook simulado correctamente en modo captura."
            : "Webhook registrado en Telegram Bot API."),
      );
      queryClient.invalidateQueries({ queryKey: ["channels"] });
    },
    onError: (err) => notifyError(err, "No se pudo registrar el webhook de Telegram."),
  });

  const copyValue = async (val: string, label: string) => {
    try {
      await navigator.clipboard.writeText(val);
      notifySuccess(`${label} copiado al portapapeles.`);
    } catch {
      notifySuccess("Selecciona y copia el valor manualmente.");
    }
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <Webhook size={20} />
        <span>Configuración de Webhook — {channel?.nombre}</span>
      </DialogTitle>

      <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
        {isLoading ? (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
            <Skeleton variant="rounded" height={48} />
            <Skeleton variant="rounded" height={48} />
            <Skeleton variant="rounded" height={72} />
          </Box>
        ) : isError || !data ? (
          <Alert severity="error">No se pudo cargar la información del webhook para este canal.</Alert>
        ) : (
          <>
            <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
              <Chip
                size="small"
                color={data.tiene_app_secret ? "success" : "warning"}
                label={data.tiene_app_secret ? "Firma HMAC configurada" : "Sin App Secret (HMAC)"}
              />
              {data.verify_token_masked && (
                <Chip size="small" variant="outlined" label={`Verify Token: ${data.verify_token_masked}`} />
              )}
            </Box>

            <Box>
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600 }}>
                URL del Webhook
              </Typography>
              <Box sx={{ display: "flex", gap: 1, mt: 0.5 }}>
                <TextField
                  value={data.webhook_url}
                  size="small"
                  fullWidth
                  slotProps={{ input: { readOnly: true, sx: { fontFamily: "monospace", fontSize: 12.5 } } }}
                />
                <Tooltip title="Copiar URL">
                  <IconButton onClick={() => copyValue(data.webhook_url, "URL del webhook")}>
                    <Copy size={16} />
                  </IconButton>
                </Tooltip>
              </Box>
            </Box>

            <Box>
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600 }}>
                Token público del canal
              </Typography>
              <Box sx={{ display: "flex", gap: 1, mt: 0.5 }}>
                <TextField
                  value={data.webhook_public_token}
                  size="small"
                  fullWidth
                  slotProps={{ input: { readOnly: true, sx: { fontFamily: "monospace", fontSize: 12.5 } } }}
                />
                <Tooltip title="Copiar token">
                  <IconButton onClick={() => copyValue(data.webhook_public_token, "Token público")}>
                    <Copy size={16} />
                  </IconButton>
                </Tooltip>
              </Box>
            </Box>

            {data.tipo === "webchat" ? (
              <Alert severity="info">
                Envía peticiones <code>POST</code> con{" "}
                <code>{`{ "session_id": "...", "nombre": "...", "contenido": "..." }`}</code> a esta URL para
                inyectar mensajes desde tu widget web.
              </Alert>
            ) : data.tipo === "telegram" ? (
              <>
                <Alert severity="info">
                  Telegram enviará actualizaciones a esta URL con la cabecera{" "}
                  <code>X-Telegram-Bot-Api-Secret-Token</code> validada contra tu <strong>Secret Token</strong>.
                </Alert>
                <Button
                  variant="outlined"
                  startIcon={
                    registerTelegramMutation.isPending ? <CircularProgress size={15} /> : <Send size={15} />
                  }
                  disabled={registerTelegramMutation.isPending || !data.tiene_app_secret}
                  onClick={() => registerTelegramMutation.mutate()}
                >
                  Ejecutar setWebhook en Telegram
                </Button>
              </>
            ) : data.tipo === "email" ? (
              <Alert severity="info">
                Endpoint de notificaciones push para Gmail Pub/Sub o Microsoft Graph. Las cuentas IMAP/SMTP se
                sincronizan automáticamente cada 5 minutos con Procrastinate.
              </Alert>
            ) : (
              <Alert severity="info">
                Configura esta URL en el panel del proveedor y asegúrate de tener el{" "}
                <strong>App Secret</strong> cargado para validar la cabecera{" "}
                <code>X-Hub-Signature-256</code>.
              </Alert>
            )}
          </>
        )}
      </DialogContent>

      <DialogActions sx={{ px: 3, py: 1.5 }}>
        <Button onClick={onClose} variant="contained">
          Cerrar
        </Button>
      </DialogActions>
    </Dialog>
  );
}
