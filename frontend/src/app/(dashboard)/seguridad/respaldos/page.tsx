"use client";

import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { BackupsStatusView } from "@/features/respaldos/components/BackupsStatusView";
import { PERMISOS } from "@/utils/permisos";

export default function RespaldosPage() {
  return (
    <PermissionGuard permission={PERMISOS.core.respaldo.ver}>
      <BackupsStatusView />
    </PermissionGuard>
  );
}
