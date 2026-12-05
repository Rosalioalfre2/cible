"use client";

import { use } from "react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { Contact360View } from "@/features/contacts/components/Contact360View";
import { PERMISOS } from "@/utils/permisos";

export default function ContactoDetallePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  return (
    <PermissionGuard permission={PERMISOS.contactos.contacto.ver}>
      <Contact360View contactId={Number(id)} />
    </PermissionGuard>
  );
}
