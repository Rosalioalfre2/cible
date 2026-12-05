"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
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
  Skeleton,
  Typography,
} from "@mui/material";
import { QrCode, RefreshCw } from "lucide-react";
import { notifyError, notifySuccess } from "@/utils/notify";
import { connectChannelQr, fetchChannelConnectionState } from "../api";
import type { Channel, EvolutionQRResponse } from "../types";

interface ChannelQrDialogProps {
  open: boolean;
  channel: Channel | null;
  qrData: EvolutionQRResponse | null;
  loadingQr: boolean;
  onClose: () => void;
  onRefreshQr: () => void;
  onStatusChanged: () => void;
}

export function ChannelQrDialog({
  open,
  channel,
  qrData,
  loadingQr,
  onClose,
  onRefreshQr,
  onStatusChanged,
}: ChannelQrDialogProps) {
  const stateQuery = useQuery({
    queryKey: ["channels", "estado-conexion", channel?.id],
    queryFn: () => fetchChannelConnectionState(channel!.id),
    enabled: open && Boolean(channel),
    refetchInterval: open ? 8000 : false,
  });

  const refreshStateMutation = useMutation({
    mutationFn: () => fetchChannelConnectionState(channel!.id),
    onSuccess: (data) => {
      onStatusChanged();
      if (data.estado === "conectado") {
        notifySuccess("¡WhatsApp QR conectado correctamente!");
      }
    },
    onError: (err) => notifyError(err, "No se pudo consultar el estado de conexión."),
  });

  const currentEstado = stateQuery.data?.estado || qrData?.estado || channel?.estado || "pendiente_qr";

  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <QrCode size={20} />
        <span>Conectar WhatsApp QR — {channel?.nombre}</span>
      </DialogTitle>

      <DialogContent dividers sx={{ display: "flex", flexDirection: "column", gap: 2, alignItems: "center" }}>
        {loadingQr ? (
          <Box sx={{ width: "100%", display: "flex", flexDirection: "column", alignItems: "center", gap: 2, py: 2 }}>
            <Skeleton variant="rounded" width={240} height={240} />
            <Skeleton variant="text" width={200} />
          </Box>
        ) : qrData ? (
          <>
            <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", justifyContent: "center" }}>
              <Chip
                size="small"
                color={currentEstado === "conectado" ? "success" : "warning"}
                label={`Estado: ${currentEstado}`}
              />
              <Chip size="small" variant="outlined" label={`Instancia: ${qrData.instance}`} />
              <Chip size="small" variant="outlined" label={`Modo: ${qrData.mode}`} />
            </Box>

            {qrData.captured && (
              <Alert severity="info" sx={{ width: "100%" }}>
                El servidor está en modo seguro (<code>{qrData.mode}</code>). El código QR mostrado es simulado
                para pruebas sin conexión externa a Evolution API.
              </Alert>
            )}

            {qrData.qr_data_url ? (
              <Box
                sx={{
                  p: 2,
                  bgcolor: "#ffffff",
                  borderRadius: 2,
                  border: 1,
                  borderColor: "divider",
                }}
              >
                <Box
                  component="img"
                  src={qrData.qr_data_url}
                  alt="Código QR WhatsApp"
                  sx={{ width: 240, height: 240, display: "block", objectFit: "contain" }}
                />
              </Box>
            ) : (
              <Alert severity="warning" sx={{ width: "100%" }}>
                No se recibió imagen QR. Verifica el código de emparejamiento o vuelve a solicitar el QR.
              </Alert>
            )}

            {qrData.pairing_code && (
              <Box sx={{ textAlign: "center" }}>
                <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                  Código de emparejamiento alternativo
                </Typography>
                <Typography variant="h6" sx={{ fontFamily: "monospace", letterSpacing: 2, fontWeight: 800 }}>
                  {qrData.pairing_code}
                </Typography>
              </Box>
            )}

            <Typography variant="body2" color="text.secondary" sx={{ textAlign: "center" }}>
              Abre WhatsApp Business en tu teléfono → Dispositivos vinculados → Vincular un dispositivo y escanea este código.
            </Typography>
          </>
        ) : (
          <Alert severity="error" sx={{ width: "100%" }}>
            No se pudo obtener el código QR.
          </Alert>
        )}
      </DialogContent>

      <DialogActions sx={{ px: 3, py: 2, justifyContent: "space-between" }}>
        <Button
          variant="outlined"
          size="small"
          onClick={() => refreshStateMutation.mutate()}
          disabled={refreshStateMutation.isPending || !channel}
          startIcon={refreshStateMutation.isPending ? <CircularProgress size={14} /> : <RefreshCw size={14} />}
        >
          Verificar estado
        </Button>
        <Box sx={{ display: "flex", gap: 1 }}>
          <Button variant="outlined" onClick={onRefreshQr} disabled={loadingQr}>
            Regenerar QR
          </Button>
          <Button variant="contained" onClick={onClose}>
            Cerrar
          </Button>
        </Box>
      </DialogActions>
    </Dialog>
  );
}

export { connectChannelQr };
