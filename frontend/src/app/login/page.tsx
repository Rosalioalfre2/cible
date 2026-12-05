"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  Alert,
  Avatar,
  Box,
  Button,
  CircularProgress,
  Divider,
  IconButton,
  Paper,
  Skeleton,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { Lock, Moon, ShieldCheck, Sun } from "lucide-react";
import { GoogleIcon } from "@/components/auth/GoogleIcon";
import { apiClient } from "@/lib/api";
import {
  getGoogleRedirectUri,
  setGoogleOAuthMode,
  useAuthProviders,
} from "@/lib/googleAuth";
import { useMarcaPublica } from "@/lib/marca";
import { useAuthStore } from "@/store/useAuthStore";
import { parseApiError } from "@/utils/apiError";
import { notifySuccess, notifyWarning } from "@/utils/notify";

export default function LoginPage() {
  const router = useRouter();
  const branding = useAuthStore((s) => s.branding);
  const { isPending: marcaCargando } = useMarcaPublica();
  const { data: authProviders } = useAuthProviders();
  const themeMode = useAuthStore((s) => s.themeMode);
  const toggleTheme = useAuthStore((s) => s.toggleTheme);
  const setSession = useAuthStore((s) => s.setSession);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [requires2FA, setRequires2FA] = useState(false);
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const logoSrc =
    themeMode === "dark"
      ? branding?.logo_oscuro_url || branding?.logo_claro_url
      : branding?.logo_claro_url || branding?.logo_oscuro_url;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setLoading(true);
    try {
      const { data, error } = await apiClient.POST("/api/core/auth/login/", {
        body: {
          email,
          password,
          totp_code: requires2FA ? totpCode : "",
        },
      });
      if (error || !data) {
        setErrorMsg(parseApiError(error, "No se pudo iniciar sesión.").message);
        return;
      }
      if (data.requires_2fa) {
        setRequires2FA(true);
        return;
      }
      if (data.access && data.refresh && data.user) {
        setSession(data.access, data.refresh, data.user);
        notifySuccess(`Bienvenido, ${data.user.nombre_completo || data.user.email}`);
        if (data.user.debe_cambiar_password) {
          notifyWarning("Tu contraseña es temporal: debes cambiarla para continuar.");
          router.replace("/seguridad");
          return;
        }
        router.replace("/");
      }
    } catch (err) {
      setErrorMsg(parseApiError(err, "No se pudo conectar con el servidor.").message);
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleLogin = async () => {
    setErrorMsg(null);
    setGoogleLoading(true);
    try {
      const { data, error } = await apiClient.POST("/api/core/auth/google/start/", {
        body: { redirect_uri: getGoogleRedirectUri() },
      });
      if (error || !data?.authorization_url) {
        setErrorMsg(parseApiError(error, "No se pudo iniciar la autenticación con Google.").message);
        setGoogleLoading(false);
        return;
      }
      setGoogleOAuthMode("login");
      window.location.assign(data.authorization_url);
    } catch (err) {
      setErrorMsg(parseApiError(err, "No se pudo conectar con el servidor.").message);
      setGoogleLoading(false);
    }
  };

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        p: 2,
        position: "relative",
      }}
    >
      <Box sx={{ position: "absolute", top: 16, right: 16 }}>
        <Tooltip title={themeMode === "dark" ? "Modo claro" : "Modo oscuro"}>
          <IconButton onClick={toggleTheme}>
            {themeMode === "dark" ? <Sun size={19} /> : <Moon size={19} />}
          </IconButton>
        </Tooltip>
      </Box>

      <Paper
        elevation={4}
        sx={{
          width: "100%",
          maxWidth: 430,
          p: 4,
          border: 1,
          borderColor: "divider",
          borderTop: 4,
          borderTopColor: "primary.main",
        }}
      >
        <Box sx={{ display: "flex", flexDirection: "column", alignItems: "center", mb: 3, textAlign: "center" }}>
          {marcaCargando && !branding ? (
            <>
              <Skeleton variant="rounded" width={52} height={52} sx={{ mb: 1.5 }} />
              <Skeleton variant="text" width={200} height={36} />
              <Skeleton variant="text" width={260} />
            </>
          ) : (
            <>
              {logoSrc ? (
                <Box
                  component="img"
                  src={logoSrc}
                  alt={branding?.nombre || "Logo"}
                  sx={{ height: 54, maxWidth: 220, objectFit: "contain", mb: 1.5 }}
                />
              ) : (
                <Avatar
                  variant="rounded"
                  sx={{ bgcolor: "primary.main", width: 52, height: 52, mb: 1.5, fontWeight: 800, fontSize: 20 }}
                >
                  {(branding?.nombre_corto || "CR").slice(0, 2).toUpperCase()}
                </Avatar>
              )}
              <Typography variant="h5" sx={{ fontWeight: 800 }}>
                {branding?.nombre || "CRM Comunicación"}
              </Typography>
              <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
                {branding?.eslogan || "Plataforma de Comunicación y Gestión de Redes Sociales"}
              </Typography>
            </>
          )}
        </Box>

        {errorMsg && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {errorMsg}
          </Alert>
        )}

        <Box component="form" onSubmit={handleSubmit} sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <TextField
            label="Correo electrónico"
            type="email"
            required
            fullWidth
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            disabled={loading || requires2FA}
          />
          <TextField
            label="Contraseña"
            type="password"
            required
            fullWidth
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={loading || requires2FA}
          />

          {requires2FA && (
            <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
              <Alert icon={<ShieldCheck size={18} />} severity="info">
                Ingresa el código de 6 dígitos de tu aplicación autenticadora.
              </Alert>
              <TextField
                label="Código 2FA (6 dígitos)"
                required
                fullWidth
                autoFocus
                slotProps={{ htmlInput: { maxLength: 6, inputMode: "numeric" } }}
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
                disabled={loading}
              />
            </Box>
          )}

          <Button
            type="submit"
            variant="contained"
            size="large"
            fullWidth
            disabled={loading || googleLoading}
            startIcon={loading ? <CircularProgress size={16} color="inherit" /> : <Lock size={16} />}
            sx={{ py: 1.2, mt: 0.5 }}
          >
            {requires2FA ? "Verificar código y entrar" : "Iniciar sesión"}
          </Button>

          {!requires2FA && authProviders?.google_enabled && (
            <>
              <Divider sx={{ my: 0.5 }}>
                <Typography variant="caption" color="text.secondary">
                  o
                </Typography>
              </Divider>
              <Button
                type="button"
                variant="outlined"
                size="large"
                fullWidth
                disabled={loading || googleLoading}
                startIcon={
                  googleLoading ? <CircularProgress size={16} color="inherit" /> : <GoogleIcon />
                }
                onClick={handleGoogleLogin}
                sx={{ py: 1.15 }}
              >
                Continuar con Google
              </Button>
            </>
          )}

          {requires2FA && (
            <Button
              variant="text"
              size="small"
              onClick={() => {
                setRequires2FA(false);
                setTotpCode("");
              }}
            >
              Volver atrás
            </Button>
          )}
        </Box>
      </Paper>
    </Box>
  );
}
