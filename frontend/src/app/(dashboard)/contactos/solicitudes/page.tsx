"use client";

import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { HabeasDataRequestsInboxView } from "@/features/contacts/components/HabeasDataRequestsInboxView";
import { PERMISOS } from "@/utils/permisos";

export default function ContactosSolicitudesPage() {
  return (
    <PermissionGuard permission={PERMISOS.contactos.habeasData.ver}>
      <HabeasDataRequestsInboxView />
    </PermissionGuard>
  );
}
