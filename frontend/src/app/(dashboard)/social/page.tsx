"use client";

import { useState } from "react";
import { Alert, Box, Tab, Tabs, Typography } from "@mui/material";
import { CalendarioTab } from "@/features/social/CalendarioTab";
import { ComentariosTab } from "@/features/social/ComentariosTab";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";

const TABS = [
  { label: "Comentarios", permiso: PERMISOS.social.comentario.ver, Vista: ComentariosTab },
  { label: "Calendario", permiso: PERMISOS.social.publicacion.ver, Vista: CalendarioTab },
];

export default function SocialPage() {
  const hydrated = useAuthStore((s) => s.hydrated);
  const tiene = useAuthStore((s) => s.hasPermission);
  const [tab, setTab] = useState(0);
  if (!hydrated) return null;
  const visibles = TABS.filter((t) => tiene(t.permiso));
  const Actual = visibles[Math.min(tab, visibles.length - 1)]?.Vista;
  return (
    <Box sx={{ maxWidth: 1200, mx: "auto" }}>
      <Typography variant="h5" sx={{ fontWeight: 800, mb: 0.5 }}>Redes sociales</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>Moderación de comentarios de Facebook e Instagram y calendario de contenido.</Typography>
      {!Actual ? <Alert severity="warning">No tienes permisos para acceder a esta sección.</Alert> : <>
        <Tabs value={Math.min(tab, visibles.length - 1)} onChange={(_, v) => setTab(v)} sx={{ mb: 3, borderBottom: 1, borderColor: "divider" }}>
          {visibles.map((t) => <Tab key={t.label} label={t.label} />)}
        </Tabs>
        <Actual />
      </>}
    </Box>
  );
}
