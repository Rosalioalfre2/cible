"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Grid,
  TextField,
  Typography,
} from "@mui/material";
import { KeyRound, Lock, LogOut, ShieldCheck } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { notifyError, notifySuccess } from "@/utils/notify";

export default function SeguridadPersonalPage() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const clearSession = useAuthStore((s) => s.clearSession);

  const [qrDataUrl, setQrDataUrl] = useState<string | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [disableCode, setDisableCode] = useState("");
  const [pwdActual, setPwdActual] = useState("");
  const [pwdNuevo, setPwdNuevo] = useState("");
  const [busy, setBusy] = useState(false);

  const refreshMe = async () => {
    const { data } = await apiClient.GET("/api/core/auth/me/");
    if (data) setUser(data);
  };

  const handleStart2FA = async () => {
    setBusy(true);
    try {
      const { data, error } = await apiClient.POST("/api/core/auth/2fa/setup/");
      if (error || !data) throw error;
      setQrDataUrl(data.qr_data_url);
      setSecret(data.secret);
    } catch (err) {
      notifyError(err, "No se pudo iniciar la configuración 2FA.");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm2FA = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const { error } = await apiClient.POST("/api/core/auth/2fa/confirm/", {
        body: { code: totpCode },
      });
      if (error) throw error;
      setQrDataUrl(null);
      setSecret(null);
      setTotpCode("");
      await refreshMe();
      notifySuccess("Doble verificación (2FA) activada.");
    } catch (err) {
      notifyError(err, "Código 2FA incorrecto.");
    } finally {
      setBusy(false);
    }
  };

  const handleDisable2FA = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const { error } = await apiClient.POST("/api/core/auth/2fa/disable/", {
        body: { code: disableCode },
      });
      if (error) throw error;
      setDisableCode("");
      await refreshMe();
      notifySuccess("Doble verificación (2FA) desactivada.");
    } catch (err) {
      notifyError(err, "No se pudo desactivar 2FA.");
    } finally {
      setBusy(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const { error } = await apiClient.POST("/api/core/auth/change-password/", {
        body: { password_actual: pwdActual, password_nuevo: pwdNuevo },
      });
      if (error) throw error;
      notifySuccess("Contraseña actualizada. Inicia sesión nuevamente.");
      clearSession();
      router.replace("/login");
    } catch (err) {
      notifyError(err, "No se pudo cambiar la contraseña.");
    } finally {
      setBusy(false);
    }
  };

  const handleLogoutAll = async () => {
    setBusy(true);
    try {
      const { error } = await apiClient.POST("/api/core/auth/logout-all/");
      if (error) throw error;
      notifySuccess("Todas tus sesiones fueron cerradas.");
      clearSession();
      router.replace("/login");
    } catch (err) {
      notifyError(err, "No se pudieron revocar las sesiones.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Box sx={{ maxWidth: 1020, mx: "auto", display: "flex", flexDirection: "column", gap: 3 }}>
      {user?.debe_cambiar_password && (
        <Alert severity="warning">
          Tu contraseña es temporal. Cámbiala en «Cambiar contraseña»: hasta entonces no podrás usar el resto de la
          aplicación.
        </Alert>
      )}
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
        <Lock size={24} />
        <Box>
          <Typography variant="h5" sx={{ fontWeight: 800 }}>
            Mi Seguridad y Doble Verificación (2FA)
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Protege tu cuenta con verificación en dos pasos, rotación de contraseña y cierre global de sesiones.
          </Typography>
        </Box>
      </Box>

      <Grid container spacing={2.5}>
        <Grid size={{ xs: 12, md: 6 }}>
          <Card variant="outlined" sx={{ height: "100%" }}>
            <CardContent sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                  Autenticación en Dos Pasos (TOTP)
                </Typography>
                <Chip
                  size="small"
                  color={user?.tiene_2fa_activo ? "success" : "warning"}
                  label={user?.tiene_2fa_activo ? "Activa" : "Desactivada"}
                />
              </Box>

              {user?.tiene_2fa_activo ? (
                <Box component="form" onSubmit={handleDisable2FA} sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
                  <Alert severity="success" icon={<ShieldCheck size={18} />}>
                    Tu cuenta está protegida con doble verificación (Google Authenticator / Authy).
                  </Alert>
                  <TextField
                    label="Código actual de 6 dígitos para desactivar"
                    size="small"
                    required
                    value={disableCode}
                    onChange={(e) => setDisableCode(e.target.value.replace(/\D/g, ""))}
                    slotProps={{ htmlInput: { maxLength: 6 } }}
                  />
                  <Button type="submit" color="error" variant="outlined" disabled={busy}>
                    Desactivar 2FA
                  </Button>
                </Box>
              ) : qrDataUrl ? (
                <Box component="form" onSubmit={handleConfirm2FA} sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
                  <Typography variant="body2" color="text.secondary">
                    Escanea este código QR con Google Authenticator, Authy o 1Password y escribe el código de 6 dígitos:
                  </Typography>
                  <Box sx={{ display: "flex", justifyContent: "center", p: 1.5, bgcolor: "#fff", borderRadius: 2 }}>
                    <Box component="img" src={qrDataUrl} alt="QR 2FA" sx={{ width: 170, height: 170 }} />
                  </Box>
                  <Typography variant="caption" color="text.secondary" sx={{ wordBreak: "break-all" }}>
                    Clave manual: <code>{secret}</code>
                  </Typography>
                  <TextField
                    label="Código de verificación (6 dígitos)"
                    size="small"
                    required
                    value={totpCode}
                    onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
                    slotProps={{ htmlInput: { maxLength: 6 } }}
                  />
                  <Button type="submit" variant="contained" disabled={busy}>
                    Confirmar y activar 2FA
                  </Button>
                </Box>
              ) : (
                <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
                  <Typography variant="body2" color="text.secondary">
                    Recomendamos activar 2FA para proteger el acceso a las conversaciones y redes sociales de la organización.
                  </Typography>
                  <Button variant="contained" startIcon={<ShieldCheck size={16} />} onClick={handleStart2FA} disabled={busy}>
                    Configurar 2FA ahora
                  </Button>
                </Box>
              )}
            </CardContent>
          </Card>
        </Grid>

        <Grid size={{ xs: 12, md: 6 }}>
          <Card variant="outlined" sx={{ height: "100%" }}>
            <CardContent sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <Typography variant="subtitle1" sx={{ fontWeight: 750 }}>
                Cambiar Contraseña y Sesiones
              </Typography>
              <Box component="form" onSubmit={handleChangePassword} sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
                <TextField
                  label="Contraseña actual"
                  type="password"
                  size="small"
                  required
                  value={pwdActual}
                  onChange={(e) => setPwdActual(e.target.value)}
                />
                <TextField
                  label="Nueva contraseña (mín. 8 caracteres)"
                  type="password"
                  size="small"
                  required
                  value={pwdNuevo}
                  onChange={(e) => setPwdNuevo(e.target.value)}
                />
                <Button type="submit" variant="contained" startIcon={<KeyRound size={16} />} disabled={busy}>
                  Actualizar contraseña
                </Button>
              </Box>

              <Alert severity="warning" sx={{ mt: 1 }}>
                Si dejaste sesión abierta en otro equipo, puedes revocar todos tus tokens activos inmediatamente.
              </Alert>
              <Button color="error" variant="outlined" startIcon={<LogOut size={16} />} onClick={handleLogoutAll} disabled={busy}>
                Cerrar todas mis sesiones activas
              </Button>
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
