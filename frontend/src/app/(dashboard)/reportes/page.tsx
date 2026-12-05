"use client";

import { useState } from "react";
import { Box, Tab, Tabs, Typography } from "@mui/material";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { ReportesView } from "@/features/campanas/ReportesView";
import { AlertaSentimiento, ReportesIATab } from "@/features/ia/ReportesIATab";
import { PERMISOS } from "@/utils/permisos";

export default function ReportesPage() {
  const [tab, setTab] = useState(0);
  return (
    <PermissionGuard permission={PERMISOS.reportes.tablero.ver}>
      <Box sx={{ maxWidth: 1100, mx: "auto" }}>
        <Typography variant="h5" sx={{ fontWeight: 800, mb: 0.5 }}>Reportes</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>SLA, tiempos de respuesta, satisfacción (CSAT) y reportes de IA.</Typography>
        <AlertaSentimiento />
        <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 3, borderBottom: 1, borderColor: "divider" }}>
          <Tab label="Indicadores" /><Tab label="Reportes IA" />
        </Tabs>
        {tab === 0 ? <ReportesView /> : <ReportesIATab />}
      </Box>
    </PermissionGuard>
  );
}
