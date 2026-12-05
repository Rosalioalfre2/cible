"use client";

import { useState } from "react";
import { Box, Tab, Tabs, Typography } from "@mui/material";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { ConocimientoTab } from "@/features/ia/ConocimientoTab";
import { PromptsTab } from "@/features/ia/PromptsTab";
import { ProveedoresTab } from "@/features/ia/ProveedoresTab";
import { RutasTab } from "@/features/ia/RutasTab";
import { SimuladorTab } from "@/features/ia/SimuladorTab";
import { TopesTab } from "@/features/ia/TopesTab";
import { PERMISOS } from "@/utils/permisos";

const TABS = [
  ["Proveedores", ProveedoresTab], ["Rutas por función", RutasTab], ["Topes de gasto", TopesTab],
  ["Prompts", PromptsTab], ["Simulador", SimuladorTab], ["Base de conocimiento", ConocimientoTab],
] as const;

export default function CentroIAPage() {
  const [tab, setTab] = useState(0);
  const Actual = TABS[tab][1];
  return (
    <PermissionGuard permission={PERMISOS.ia.proveedor.ver}>
      <Box sx={{ maxWidth: 1000, mx: "auto" }}>
        <Typography variant="h5" sx={{ fontWeight: 800, mb: 0.5 }}>Centro de IA</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>Proveedores, rutas por función, topes de gasto, prompts y conocimiento.</Typography>
        <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" scrollButtons="auto" sx={{ mb: 3, borderBottom: 1, borderColor: "divider" }}>
          {TABS.map(([l]) => <Tab key={l} label={l} />)}
        </Tabs>
        <Actual />
      </Box>
    </PermissionGuard>
  );
}
