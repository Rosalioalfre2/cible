"use client";

import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { ContactsDirectoryView } from "@/features/contacts/components/ContactsDirectoryView";
import { PERMISOS } from "@/utils/permisos";

export default function ContactosPage() {
  return (
    <PermissionGuard permission={PERMISOS.contactos.contacto.ver}>
      <ContactsDirectoryView />
    </PermissionGuard>
  );
}
