"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AppBar,
  Avatar,
  Box,
  Chip,
  Divider,
  Drawer,
  IconButton,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Skeleton,
  Toolbar,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  Building2,
  ContactRound,
  FileLock2,
  HardDrive,
  Home,
  KanbanSquare,
  Lock,
  LogOut,
  Mail,
  Megaphone,
  Share2,
  BarChart3,
  Gauge,
  DatabaseZap,
  Menu,
  MessageSquare,
  Moon,
  Palette,
  Radio,
  ScrollText,
  Search,
  ShieldCheck,
  Sparkles,
  Star,
  Sun,
  Users,
  Workflow,
  Globe,
} from "lucide-react";
import { SoporteBanner } from "@/features/plataforma/components/SoporteBanner";
import { apiClient } from "@/lib/api";
import { useMarcaPublica } from "@/lib/marca";
import { useAuthStore } from "@/store/useAuthStore";
import { esAdminPlataforma, PERMISOS } from "@/utils/permisos";
import { notifySuccess } from "@/utils/notify";
import { CommandPalette } from "./CommandPalette";

const DRAWER_WIDTH = 264;

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);

  const hydrated = useAuthStore((s) => s.hydrated);
  const accessToken = useAuthStore((s) => s.accessToken);
  const refreshToken = useAuthStore((s) => s.refreshToken);
  const user = useAuthStore((s) => s.user);
  const branding = useAuthStore((s) => s.branding);
  const themeMode = useAuthStore((s) => s.themeMode);
  const toggleTheme = useAuthStore((s) => s.toggleTheme);
  const setUser = useAuthStore((s) => s.setUser);
  const clearSession = useAuthStore((s) => s.clearSession);
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const { isPending: marcaCargando } = useMarcaPublica();

  useEffect(() => {
    if (!hydrated) return;
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    apiClient
      .GET("/api/core/auth/me/")
      .then(({ data, error }) => {
        if (error || !data) {
          clearSession();
          router.replace("/login");
        } else {
          setUser(data);
        }
      })
      .catch(() => {});
  }, [hydrated, accessToken, router, setUser, clearSession]);

  const handleLogout = async () => {
    try {
      await apiClient.POST("/api/core/auth/logout/", {
        body: { refresh: refreshToken ?? "" },
      });
    } catch {
      // Continuar limpieza local
    }
    clearSession();
    notifySuccess("Sesión cerrada.");
    router.replace("/login");
  };

  if (!hydrated || !accessToken) {
    return (
      <Box sx={{ p: 4, maxWidth: 960, mx: "auto" }}>
        <Skeleton variant="rounded" height={56} sx={{ mb: 2 }} />
        <Skeleton variant="rounded" height={240} />
      </Box>
    );
  }

  const logoSrc =
    themeMode === "dark"
      ? branding?.logo_oscuro_url || branding?.logo_claro_url
      : branding?.logo_claro_url || branding?.logo_oscuro_url;

  const navGroups = [
    {
      title: "Comunicación",
      items: [
        { label: "Inicio", href: "/", icon: Home, perm: null, soon: false },
        { label: "Bandeja Omnicanal", href: "/inbox", icon: MessageSquare, perm: PERMISOS.inbox.conversacion.ver, soon: false },
        { label: "Contactos 360°", href: "/contactos", icon: ContactRound, perm: PERMISOS.contactos.contacto.ver, soon: false },
        { label: "Solicitudes Habeas Data", href: "/contactos/solicitudes", icon: FileLock2, perm: PERMISOS.contactos.habeasData.ver, soon: false },
        { label: "Tablero de Seguimiento", href: "/seguimiento", icon: KanbanSquare, perm: PERMISOS.seguimiento.caso.ver, soon: false },
        { label: "Flujos y Redes", href: "/flujos", icon: Workflow, perm: PERMISOS.flujos.flujo.ver, soon: false },
        { label: "Campañas", href: "/campanas", icon: Megaphone, perm: PERMISOS.campanas.campana.ver, soon: false },
        { label: "Redes sociales", href: "/social", icon: Share2, perm: PERMISOS.social.comentario.ver, soon: false },
        { label: "Indicadores", href: "/indicadores", icon: Gauge, perm: PERMISOS.seguimiento.caso.ver, soon: false },
        { label: "Reportes", href: "/reportes", icon: BarChart3, perm: PERMISOS.reportes.tablero.ver, soon: false },
      ],
    },
    {
      title: "Organización y Seguridad",
      items: [
        { label: "Canales", href: "/configuracion/canales", icon: Radio, perm: PERMISOS.canales.canal.ver, soon: false },
        { label: "Correo Electrónico", href: "/configuracion/canales/correo", icon: Mail, perm: PERMISOS.canales.correo.ver, soon: false },
        { label: "Centro de IA", href: "/configuracion/ia", icon: Sparkles, perm: PERMISOS.ia.proveedor.ver, soon: false },
        { label: "Encuesta CSAT", href: "/configuracion/csat", icon: Star, perm: PERMISOS.campanas.campana.ver, soon: false },
        { label: "Importar datos", href: "/configuracion/importacion", icon: DatabaseZap, perm: PERMISOS.importacion.datos.importar, soon: false },
        { label: "Identidad y Marca", href: "/configuracion/marca", icon: Palette, perm: PERMISOS.core.marca.ver, soon: false },
        { label: "Usuarios", href: "/administracion/usuarios", icon: Users, perm: PERMISOS.core.usuario.ver, soon: false },
        { label: "Roles y Permisos", href: "/administracion/roles", icon: ShieldCheck, perm: PERMISOS.core.rol.ver, soon: false },
        { label: "Áreas / Equipos", href: "/administracion/areas", icon: Building2, perm: PERMISOS.core.departamento.ver, soon: false },
        { label: "Mi Seguridad y 2FA", href: "/seguridad", icon: Lock, perm: null, soon: false },
        { label: "Bitácora de Auditoría", href: "/seguridad/auditoria", icon: ScrollText, perm: PERMISOS.core.auditoria.ver, soon: false },
        { label: "Respaldos", href: "/seguridad/respaldos", icon: HardDrive, perm: PERMISOS.core.respaldo.ver, soon: false },
      ],
    },
    {
      title: "Plataforma",
      items: [
        { label: "Organizaciones", href: "/plataforma", icon: Globe, perm: PERMISOS.plataforma.organizacion.ver, soon: false },
      ],
    },
  ];

  const esPlataforma = esAdminPlataforma(user?.permisos);

  const drawerContent = (
    <Box sx={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <Box sx={{ p: 2, display: "flex", alignItems: "center", gap: 1.5 }}>
        {marcaCargando && !branding ? (
          <>
            <Skeleton variant="rounded" width={36} height={36} />
            <Skeleton variant="text" width={120} />
          </>
        ) : (
          <>
            {logoSrc ? (
              <Box
                component="img"
                src={logoSrc}
                alt={branding?.nombre || "Logo"}
                sx={{ height: 36, maxWidth: 160, objectFit: "contain" }}
              />
            ) : (
              <Avatar
                variant="rounded"
                sx={{ bgcolor: "primary.main", width: 36, height: 36, fontWeight: 800, fontSize: 15 }}
              >
                {(branding?.nombre_corto || "CR").slice(0, 2).toUpperCase()}
              </Avatar>
            )}
            <Box sx={{ minWidth: 0 }}>
              <Typography variant="subtitle2" noWrap sx={{ fontWeight: 750 }}>
                {branding?.nombre_corto || branding?.nombre || "Cible"}
              </Typography>
              <Typography variant="caption" color="text.secondary" noWrap sx={{ display: "block" }}>
                Comunicación & Redes
              </Typography>
            </Box>
          </>
        )}
      </Box>

      <Divider />

      <Box sx={{ flex: 1, overflowY: "auto", px: 1.25, py: 1.5 }}>
        {navGroups.map((group) => {
          // Los permisos plataforma:* solo existen en el administrador de plataforma; hasPermission da true a cualquier superusuario.
          const visible = group.items.filter((i) =>
            i.perm === PERMISOS.plataforma.organizacion.ver ? esPlataforma : !i.perm || hasPermission(i.perm),
          );
          if (visible.length === 0) return null;
          return (
            <Box key={group.title} sx={{ mb: 2 }}>
              <Typography
                variant="caption"
                color="text.secondary"
                sx={{ px: 1.5, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.05em" }}
              >
                {group.title}
              </Typography>
              <List dense sx={{ mt: 0.5 }}>
                {visible.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  return (
                    <ListItemButton
                      key={item.href}
                      component={Link}
                      href={item.href}
                      selected={active}
                      onClick={() => setMobileOpen(false)}
                      sx={{ borderRadius: 2, mb: 0.35 }}
                    >
                      <ListItemIcon sx={{ minWidth: 34 }}>
                        <Icon size={17} />
                      </ListItemIcon>
                      <ListItemText
                        primary={item.label}
                        slotProps={{ primary: { sx: { fontSize: 13.5, fontWeight: active ? 700 : 500 } } }}
                      />
                      {item.soon && <Chip label="Pronto" size="small" sx={{ height: 20, fontSize: 10 }} />}
                    </ListItemButton>
                  );
                })}
              </List>
            </Box>
          );
        })}
      </Box>

      <Divider />
      <Box sx={{ p: 1.5, display: "flex", alignItems: "center", gap: 1.25 }}>
        <Avatar sx={{ width: 34, height: 34, bgcolor: "secondary.main", fontSize: 13, fontWeight: 700 }}>
          {(user?.nombre_completo || user?.email || "U").slice(0, 2).toUpperCase()}
        </Avatar>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography variant="body2" noWrap sx={{ fontWeight: 650 }}>
            {user?.nombre_completo || user?.email}
          </Typography>
          <Typography variant="caption" color="text.secondary" noWrap sx={{ display: "block" }}>
            {user?.rol_nombre || (user?.is_superuser ? "SuperAdmin" : "Sin rol")}
          </Typography>
        </Box>
        <Tooltip title="Cerrar sesión">
          <IconButton size="small" onClick={handleLogout}>
            <LogOut size={16} />
          </IconButton>
        </Tooltip>
      </Box>
    </Box>
  );

  return (
    <Box sx={{ display: "flex", minHeight: "100vh" }}>
      <AppBar
        position="fixed"
        color="inherit"
        elevation={0}
        sx={{
          width: { md: `calc(100% - ${DRAWER_WIDTH}px)` },
          ml: { md: `${DRAWER_WIDTH}px` },
          borderBottom: 1,
          borderColor: "divider",
          bgcolor: "background.paper",
        }}
      >
        <Toolbar sx={{ gap: 1.5 }}>
          <IconButton
            edge="start"
            onClick={() => setMobileOpen(!mobileOpen)}
            sx={{ display: { md: "none" } }}
          >
            <Menu size={20} />
          </IconButton>

          <Box
            onClick={() => setCmdOpen(true)}
            sx={{
              display: "flex",
              alignItems: "center",
              gap: 1,
              px: 1.5,
              py: 0.75,
              borderRadius: 2,
              border: 1,
              borderColor: "divider",
              cursor: "pointer",
              color: "text.secondary",
              minWidth: { xs: 160, sm: 280 },
            }}
          >
            <Search size={15} />
            <Typography variant="body2" sx={{ flex: 1, fontSize: 13 }}>
              Buscar sección o acción...
            </Typography>
            <Chip label="Ctrl+K" size="small" sx={{ height: 20, fontSize: 10 }} />
          </Box>

          <Box sx={{ flex: 1 }} />

          <Chip
            size="small"
            color={user?.en_servicio ? "success" : "default"}
            label={user?.en_servicio ? "En servicio" : "Ausente"}
            variant="outlined"
          />

          <Tooltip title={themeMode === "dark" ? "Cambiar a modo claro" : "Cambiar a modo oscuro"}>
            <IconButton onClick={toggleTheme} size="small">
              {themeMode === "dark" ? <Sun size={18} /> : <Moon size={18} />}
            </IconButton>
          </Tooltip>
        </Toolbar>
      </AppBar>

      <Box component="nav" sx={{ width: { md: DRAWER_WIDTH }, flexShrink: { md: 0 } }}>
        <Drawer
          variant="temporary"
          open={mobileOpen}
          onClose={() => setMobileOpen(false)}
          ModalProps={{ keepMounted: true }}
          sx={{
            display: { xs: "block", md: "none" },
            "& .MuiDrawer-paper": { width: DRAWER_WIDTH },
          }}
        >
          {drawerContent}
        </Drawer>
        <Drawer
          variant="permanent"
          open
          sx={{
            display: { xs: "none", md: "block" },
            "& .MuiDrawer-paper": { width: DRAWER_WIDTH, borderRight: 1, borderColor: "divider" },
          }}
        >
          {drawerContent}
        </Drawer>
      </Box>

      <Box
        component="main"
        sx={{
          flexGrow: 1,
          p: { xs: 2, sm: 3 },
          width: { md: `calc(100% - ${DRAWER_WIDTH}px)` },
          mt: 8,
        }}
      >
        <SoporteBanner />
        {children}
      </Box>

      <CommandPalette open={cmdOpen} onOpenChange={setCmdOpen} />
    </Box>
  );
}
