"use client";

import { Box, Typography } from "@mui/material";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { CsatConfig } from "@/features/campanas/CsatConfig";
import { PERMISOS } from "@/utils/permisos";

export default function CsatConfigPage() {
  return (
    <PermissionGuard permission={PERMISOS.campanas.campana.ver}>
      <Box sx={{ maxWidth: 1000, mx: "auto" }}>
        <Typography variant="h5" sx={{ fontWeight: 800, mb: 0.5 }}>Encuesta CSAT</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
          Al cerrar una conversación se pregunta por el mismo canal una calificación de 1 a 5; la respuesta alimenta el reporte CSAT.
        </Typography>
        <CsatConfig />
      </Box>
    </PermissionGuard>
  );
}
