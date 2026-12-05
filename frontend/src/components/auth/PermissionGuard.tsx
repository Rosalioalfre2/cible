"use client";

import { Alert, Box } from "@mui/material";
import { useAuthStore } from "@/store/useAuthStore";

interface PermissionGuardProps {
  permission: string;
  children: React.ReactNode;
  fallback?: React.ReactNode;
}

export function PermissionGuard({ permission, children, fallback }: PermissionGuardProps) {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const hydrated = useAuthStore((s) => s.hydrated);

  if (!hydrated) return null;
  if (!hasPermission(permission)) {
    return (
      fallback ?? (
        <Box sx={{ p: 3 }}>
          <Alert severity="warning">
            No tienes permisos para acceder a esta sección (<code>{permission}</code>).
          </Alert>
        </Box>
      )
    );
  }
  return <>{children}</>;
}
