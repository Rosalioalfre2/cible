"use client";

import { useState } from "react";
import { Box, Tab, Tabs, Typography } from "@mui/material";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { CampanasTab } from "@/features/campanas/CampanasTab";
import { PlantillasTab } from "@/features/campanas/PlantillasTab";
import { ZonasTab } from "@/features/campanas/ZonasTab";
import { SecuenciasTab } from "@/features/campanas/SecuenciasTab";
import { PERMISOS } from "@/utils/permisos";

const TABS = [["Campañas", CampanasTab], ["Plantillas Meta", PlantillasTab], ["Secuencias Drip", SecuenciasTab], ["Zonas horarias", ZonasTab]] as const;

export default function CampanasPage() {
  const [tab, setTab] = useState(0);
  const Actual = TABS[tab][1];
  return (
    <PermissionGuard permission={PERMISOS.campanas.campana.ver}>
      <Box sx={{ maxWidth: 1100, mx: "auto" }}>
        <Typography variant="h5" sx={{ fontWeight: 800, mb: 0.5 }}>Campañas</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>Campañas informativas con límites anti-ban, plantillas de Meta y secuencias Drip.</Typography>
        <Tabs value={tab} onChange={(_, v) => setTab(v)} sx={{ mb: 3, borderBottom: 1, borderColor: "divider" }}>
          {TABS.map(([l]) => <Tab key={l} label={l} />)}
        </Tabs>
        <Actual />
      </Box>
    </PermissionGuard>
  );
}
