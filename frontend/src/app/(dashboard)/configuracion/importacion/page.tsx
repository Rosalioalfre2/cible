"use client";

import { Box, Typography } from "@mui/material";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { ImportacionWizard } from "@/features/campanas/ImportacionWizard";
import { PERMISOS } from "@/utils/permisos";

export default function ImportacionPage() {
  return (
    <PermissionGuard permission={PERMISOS.importacion.datos.importar}>
      <Box sx={{ maxWidth: 900, mx: "auto" }}>
        <Typography variant="h5" sx={{ fontWeight: 800, mb: 0.5 }}>Importación de datos</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>Sube las exportaciones, simula la importación y confírmala cuando no haya errores.</Typography>
        <ImportacionWizard />
      </Box>
    </PermissionGuard>
  );
}
