"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Alert,
  Avatar,
  Box,
  Button,
  CircularProgress,
  Paper,
  Skeleton,
  TextField,
  Typography,
} from "@mui/material";
import { ArrowLeft, ShieldCheck } from "lucide-react";
import { apiClient } from "@/lib/api";
import { consumeGoogleOAuthMode, type GoogleOAuthMode } from "@/lib/googleAuth";
import { useMarcaPublica } from "@/lib/marca";
import { useAuthStore } from "@/store/useAuthStore";
import { parseApiError } from "@/utils/apiError";
import { notifySuccess, notifyWarning } from "@/utils/notify";

function GoogleCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const hydrated = useAuthStore((s) => s.hydrated);
  const branding = useAuthStore((s) => s.branding);
  const themeMode = useAuthStore((s) => s.themeMode);
  const setSession = useAuthStore((s) => s.setSession);
  const setUser = useAuthStore((s) => s.setUser);
  const { isPending: marcaCargando } = useMarcaPublica();

  const oauthError = searchParams.get("error");
  const code = searchParams.get("code");
  const state = searchParams.get("state");

  const initialParamError = oauthError
    ? oauthError === "access_denied"
      ? "Cancelaste la autorización con Google."
      : "Google devolvió un error al procesar la autenticación."
    : !code || !state
      ? "Faltan parámetros de retorno de Google. Intenta nuevamente."
      : null;

  const processedRef = useRef(false);
  const [mode, setMode] = useState<GoogleOAuthMode>("login");
  const [statusMsg, setStatusMsg] = useState("Validando acceso con Google...");
  const [apiErrorMsg, setApiErrorMsg] = useState<string | null>(null);
  const [challengeToken, setChallengeToken] = useState<string | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [verifying2FA, setVerifying2FA] = useState(false);

  const errorMsg = apiErrorMsg ?? initialParamError;

  const logoSrc =
    themeMode === "dark"
      ? branding?.logo_oscuro_url || branding?.logo_claro_url
      : branding?.logo_claro_url || branding?.logo_oscuro_url;

  useEffect(() => {
    if (!hydrated || processedRef.current) return;
    processedRef.current = true;

    const currentMode = consumeGoogleOAuthMode();
    if (initialParamError || !code || !state) {
      if (currentMode === "link") {
        queueMicrotask(() => setMode("link"));
      }
      return;
    }

    const run = async () => {
      setMode(currentMode);
      try {
        if (currentMode === "link" && useAuthStore.getState().accessToken) {
          setStatusMsg("Vinculando tu cuenta de Google...");
          const { data, error } = await apiClient.POST("/api/core/auth/google/link/confirm/", {
            body: { code, state },
          });
          if (error || !data) {
            setApiErrorMsg(parseApiError(error, "No se pudo vincular tu cuenta de Google.").message);
            return;
          }
          setUser(data);
          notifySuccess("Cuenta de Google vinculada correctamente.");
          router.replace("/seguridad");
          return;
        }

        const { data, error } = await apiClient.POST("/api/core/auth/google/callback/", {
          body: { code, state },
        });
        if (error || !data) {
          setApiErrorMsg(parseApiError(error, "No se pudo iniciar sesión con Google.").message);
          return;
        }
        if (data.requires_2fa && data.challenge_token) {
          setChallengeToken(data.challenge_token);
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
          return;
        }
        setApiErrorMsg("Respuesta inesperada del servidor al validar Google.");
      } catch (err) {
        setApiErrorMsg(parseApiError(err, "No se pudo conectar con el servidor.").message);
      }
    };

    void run();
  }, [code, hydrated, initialParamError, router, setSession, setUser, state]);

  const handleVerify2FA = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!challengeToken) return;
    setApiErrorMsg(null);
    setVerifying2FA(true);
    try {
      const { data, error } = await apiClient.POST("/api/core/auth/google/verify-2fa/", {
        body: { challenge_token: challengeToken, totp_code: totpCode },
      });
      if (error || !data) {
        setApiErrorMsg(parseApiError(error, "Código de verificación 2FA inválido.").message);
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
      setApiErrorMsg(parseApiError(err, "No se pudo verificar el código 2FA.").message);
    } finally {
      setVerifying2FA(false);
    }
  };

  const backHref = mode === "link" ? "/seguridad" : "/login";
  const backLabel = mode === "link" ? "Volver a Mi Seguridad" : "Volver al inicio de sesión";

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        p: 2,
      }}
    >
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
              <Skeleton variant="text" width={180} height={34} />
            </>
          ) : (
            <>
              {logoSrc ? (
                <Box
                  component="img"
                  src={logoSrc}
                  alt={branding?.nombre || "Logo"}
                  sx={{ height: 50, maxWidth: 220, objectFit: "contain", mb: 1.5 }}
                />
              ) : (
                <Avatar
                  variant="rounded"
                  sx={{ bgcolor: "primary.main", width: 50, height: 50, mb: 1.5, fontWeight: 800, fontSize: 19 }}
                >
                  {(branding?.nombre_corto || "CR").slice(0, 2).toUpperCase()}
                </Avatar>
              )}
              <Typography variant="h6" sx={{ fontWeight: 800 }}>
                {branding?.nombre || "CRM Comunicación"}
              </Typography>
            </>
          )}
        </Box>

        {errorMsg && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {errorMsg}
          </Alert>
        )}

        {challengeToken ? (
          <Box component="form" onSubmit={handleVerify2FA} sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <Alert icon={<ShieldCheck size={18} />} severity="info">
              Tu identidad de Google fue verificada. Ingresa el código de 6 dígitos de tu aplicación autenticadora.
            </Alert>
            <TextField
              label="Código 2FA (6 dígitos)"
              required
              fullWidth
              autoFocus
              slotProps={{ htmlInput: { maxLength: 6, inputMode: "numeric" } }}
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
              disabled={verifying2FA}
            />
            <Button
              type="submit"
              variant="contained"
              size="large"
              fullWidth
              disabled={verifying2FA}
              startIcon={verifying2FA ? <CircularProgress size={16} color="inherit" /> : <ShieldCheck size={16} />}
            >
              Verificar código y entrar
            </Button>
            <Button variant="text" size="small" startIcon={<ArrowLeft size={15} />} onClick={() => router.replace("/login")}>
              Volver al inicio de sesión
            </Button>
          </Box>
        ) : errorMsg ? (
          <Button
            variant="contained"
            fullWidth
            startIcon={<ArrowLeft size={16} />}
            onClick={() => router.replace(backHref)}
          >
            {backLabel}
          </Button>
        ) : (
          <Box sx={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 2, py: 2 }}>
            <CircularProgress size={32} />
            <Typography variant="body2" color="text.secondary">
              {statusMsg}
            </Typography>
          </Box>
        )}
      </Paper>
    </Box>
  );
}

export default function GoogleCallbackPage() {
  return (
    <Suspense
      fallback={
        <Box sx={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
          <CircularProgress />
        </Box>
      }
    >
      <GoogleCallbackContent />
    </Suspense>
  );
}
