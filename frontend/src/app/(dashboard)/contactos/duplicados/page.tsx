"use client";

import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { DuplicatesView } from "@/features/contacts/components/DuplicatesView";
import { PERMISOS } from "@/utils/permisos";

export default function ContactosDuplicadosPage() {
  return (
    <PermissionGuard permission={PERMISOS.contactos.contacto.fusionar}>
      <DuplicatesView />
    </PermissionGuard>
  );
}
