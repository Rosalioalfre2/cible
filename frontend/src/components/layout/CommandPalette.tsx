"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import { Box, Paper, Typography } from "@mui/material";
import {
  Building2,
  Home,
  Layers,
  Lock,
  Palette,
  ScrollText,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";

interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CommandPalette({ open, onOpenChange }: CommandPaletteProps) {
  const router = useRouter();
  const hasPermission = useAuthStore((s) => s.hasPermission);

  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        onOpenChange(!open);
      }
    };
    document.addEventListener("keydown", down);
    return () => document.removeEventListener("keydown", down);
  }, [open, onOpenChange]);

  const go = (href: string) => {
    onOpenChange(false);
    router.push(href);
  };

  if (!open) return null;

  const items = [
    { label: "Inicio / Resumen", href: "/", icon: Home, perm: null },
    { label: "Identidad y Marca (Logos y Colores)", href: "/configuracion/marca", icon: Palette, perm: PERMISOS.core.marca.ver },
    { label: "Usuarios del Equipo", href: "/administracion/usuarios", icon: Users, perm: PERMISOS.core.usuario.ver },
    { label: "Roles y Permisos", href: "/administracion/roles", icon: ShieldCheck, perm: PERMISOS.core.rol.ver },
    { label: "Áreas / Departamentos", href: "/administracion/areas", icon: Building2, perm: PERMISOS.core.departamento.ver },
    { label: "Mi Seguridad y 2FA", href: "/seguridad", icon: Lock, perm: null },
    { label: "Bitácora de Auditoría", href: "/seguridad/auditoria", icon: ScrollText, perm: PERMISOS.core.auditoria.ver },
    { label: "Módulos Próximas Fases", href: "/", icon: Layers, perm: null },
  ].filter((i) => !i.perm || hasPermission(i.perm));

  return (
    <Command.Dialog open={open} onOpenChange={onOpenChange} label="Búsqueda rápida">
      <Paper
        elevation={12}
        sx={{
          width: "min(560px, 92vw)",
          overflow: "hidden",
          border: 1,
          borderColor: "divider",
        }}
      >
        <Box sx={{ p: 1.5, borderBottom: 1, borderColor: "divider" }}>
          <Command.Input
            placeholder="Ir a sección, configuración o seguridad... (Esc para cerrar)"
            style={{
              width: "100%",
              background: "transparent",
              border: "none",
              outline: "none",
              color: "inherit",
              fontSize: 14,
            }}
          />
        </Box>
        <Command.List style={{ maxHeight: 340, overflowY: "auto", padding: 8 }}>
          <Command.Empty>
            <Typography variant="body2" color="text.secondary" sx={{ p: 2, textAlign: "center" }}>
              No se encontraron resultados.
            </Typography>
          </Command.Empty>
          <Command.Group heading="Navegación rápida">
            {items.map((item) => {
              const Icon = item.icon;
              return (
                <Command.Item
                  key={item.label}
                  onSelect={() => go(item.href)}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    padding: "9px 12px",
                    borderRadius: 8,
                    cursor: "pointer",
                  }}
                >
                  <Icon size={16} />
                  <span>{item.label}</span>
                </Command.Item>
              );
            })}
          </Command.Group>
        </Command.List>
      </Paper>
    </Command.Dialog>
  );
}
