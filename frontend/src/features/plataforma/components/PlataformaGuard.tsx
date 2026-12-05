"use client";

import Link from "next/link";
import { Alert, Box, Button, Skeleton } from "@mui/material";
import { useAuthStore } from "@/store/useAuthStore";
import { esAdminPlataforma } from "@/utils/permisos";

/** Muestra la sección solo al administrador de plataforma. Mientras carga el usuario, muestra Skeleton. */
export function PlataformaGuard({ children }: { children: React.ReactNode }) {
  const user = useAuthStore((s) => s.user);

  if (!user) {
    return (
      <Box sx={{ maxWidth: 1100, mx: "auto" }}>
        <Skeleton variant="rounded" height={200} />
      </Box>
    );
  }
  if (!esAdminPlataforma(user.permisos)) {
    return (
      <Box sx={{ p: 3 }}>
        <Alert severity="warning">Esta sección es solo para administradores de plataforma.</Alert>
      </Box>
    );
  }
  if (!user.tiene_2fa_activo) {
    return (
      <Box sx={{ p: 3, display: "flex", flexDirection: "column", gap: 2, alignItems: "flex-start" }}>
        <Alert severity="warning">
          La doble verificación (2FA) es obligatoria para administrar la plataforma. Actívala en tu perfil de
          seguridad y vuelve a iniciar sesión.
        </Alert>
        <Button component={Link} href="/seguridad" variant="contained">
          Activar 2FA
        </Button>
      </Box>
    );
  }
  return <>{children}</>;
}
