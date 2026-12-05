"use client";

import { Suspense } from "react";
import { Box, Skeleton } from "@mui/material";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { SeguimientoWorkspace } from "@/features/crm/components/SeguimientoWorkspace";
import { PERMISOS } from "@/utils/permisos";

export default function SeguimientoPage() {
  return (
    <PermissionGuard permission={PERMISOS.seguimiento.caso.ver}>
      <Suspense
        fallback={
          <Box sx={{ maxWidth: 1440, mx: "auto", display: "flex", flexDirection: "column", gap: 2 }}>
            <Skeleton variant="rounded" height={56} />
            <Skeleton variant="rounded" height={420} />
          </Box>
        }
      >
        <SeguimientoWorkspace />
      </Suspense>
    </PermissionGuard>
  );
}
