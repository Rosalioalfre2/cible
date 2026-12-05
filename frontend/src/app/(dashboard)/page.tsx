"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Grid,
  Skeleton,
  Typography,
} from "@mui/material";
import { Building2, Lock, Palette, ScrollText, ShieldCheck, Users } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";

export default function DashboardHomePage() {
  const user = useAuthStore((s) => s.user);
  const branding = useAuthStore((s) => s.branding);
  const hasPermission = useAuthStore((s) => s.hasPermission);

  const { data: health, isLoading: healthLoading } = useQuery({
    queryKey: ["core", "health"],
    queryFn: async () => {
      const { data } = await apiClient.GET("/api/core/health/");
      return data;
    },
  });

  const quickCards = [
    {
      title: "Identidad y Marca",
      desc: "Configura nombre de la organización, logos claro/oscuro, favicon y colores.",
      href: "/configuracion/marca",
      icon: Palette,
      perm: PERMISOS.core.marca.ver,
    },
    {
      title: "Usuarios del Equipo",
      desc: "Administra cuentas, roles, áreas asignadas y desbloqueo de accesos.",
      href: "/administracion/usuarios",
      icon: Users,
      perm: PERMISOS.core.usuario.ver,
    },
    {
      title: "Roles y Permisos",
      desc: "Control granular por módulo (modulo:entidad:accion) almacenado en PostgreSQL.",
      href: "/administracion/roles",
      icon: ShieldCheck,
      perm: PERMISOS.core.rol.ver,
    },
    {
      title: "Áreas / Departamentos",
      desc: "Organiza equipos de Comunicaciones, Atención y Programas.",
      href: "/administracion/areas",
      icon: Building2,
      perm: PERMISOS.core.departamento.ver,
    },
    {
      title: "Mi Seguridad y 2FA",
      desc: "Activa doble verificación con código QR, cambia contraseña o cierra sesiones.",
      href: "/seguridad",
      icon: Lock,
      perm: null,
    },
    {
      title: "Bitácora de Auditoría",
      desc: "Registro inmutable de inicios de sesión, bloqueos y cambios administrativos.",
      href: "/seguridad/auditoria",
      icon: ScrollText,
      perm: PERMISOS.core.auditoria.ver,
    },
  ].filter((c) => !c.perm || hasPermission(c.perm));

  return (
    <Box sx={{ maxWidth: 1200, mx: "auto", display: "flex", flexDirection: "column", gap: 3 }}>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 2 }}>
        <Box>
          <Typography variant="h4" sx={{ fontWeight: 800 }}>
            Hola, {user?.nombre_completo || user?.email}
          </Typography>
          <Typography color="text.secondary">
            {branding?.nombre || "CRM Comunicación"} · Fase 1 operativa (Seguridad, Marca y Administración)
          </Typography>
        </Box>

        <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
          {healthLoading ? (
            <Skeleton variant="rounded" width={220} height={32} />
          ) : (
            <>
              <Chip
                color={health?.status === "ok" ? "success" : "warning"}
                label={`API: ${health?.status?.toUpperCase() || "OK"}`}
                size="small"
              />
              <Chip
                color={health?.outbound_mode === "captura" ? "warning" : "success"}
                variant="outlined"
                label={`Modo envío: ${health?.outbound_mode || "captura"}`}
                size="small"
              />
              <Chip
                color={user?.tiene_2fa_activo ? "success" : "default"}
                variant="outlined"
                label={user?.tiene_2fa_activo ? "2FA Activo ✓" : "2FA Inactivo"}
                size="small"
              />
            </>
          )}
        </Box>
      </Box>

      <Grid container spacing={2}>
        {quickCards.map((item) => {
          const Icon = item.icon;
          return (
            <Grid size={{ xs: 12, sm: 6, md: 4 }} key={item.href}>
              <Card variant="outlined" sx={{ height: "100%", display: "flex", flexDirection: "column" }}>
                <CardContent sx={{ flex: 1, display: "flex", flexDirection: "column", gap: 1.25 }}>
                  <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                    <Icon size={20} />
                    <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                      {item.title}
                    </Typography>
                  </Box>
                  <Typography variant="body2" color="text.secondary" sx={{ flex: 1 }}>
                    {item.desc}
                  </Typography>
                  <Box>
                    <Button component={Link} href={item.href} size="small" variant="outlined">
                      Abrir
                    </Button>
                  </Box>
                </CardContent>
              </Card>
            </Grid>
          );
        })}
      </Grid>
    </Box>
  );
}
