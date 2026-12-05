"use client";

import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { ListaFlujos } from "@/features/flujos/ListaFlujos";
import { PERMISOS } from "@/utils/permisos";

export default function FlujosPage() {
  return (
    <PermissionGuard permission={PERMISOS.flujos.flujo.ver}>
      <ListaFlujos />
    </PermissionGuard>
  );
}
