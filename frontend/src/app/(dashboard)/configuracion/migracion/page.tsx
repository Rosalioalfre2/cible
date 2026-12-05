"use client";

import { Box, Typography } from "@mui/material";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { MigracionWizard } from "@/features/campanas/MigracionWizard";
import { PERMISOS } from "@/utils/permisos";

export default function MigracionPage() {
  return (
    <PermissionGuard permission={PERMISOS.migracion.aumenta2.importar}>
      <Box sx={{ maxWidth: 900, mx: "auto" }}>
        <Typography variant="h5" sx={{ fontWeight: 800, mb: 0.5 }}>Migración desde Aumenta2</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>Sube las exportaciones, simula la importación y confírmala cuando no haya errores.</Typography>
        <MigracionWizard />
      </Box>
    </PermissionGuard>
  );
}
