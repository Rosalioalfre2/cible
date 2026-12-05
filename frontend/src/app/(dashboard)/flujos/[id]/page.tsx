"use client";

import { use } from "react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { EditorFlujo } from "@/features/flujos/EditorFlujo";
import { PERMISOS } from "@/utils/permisos";

export default function FlujoEditorPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <PermissionGuard permission={PERMISOS.flujos.flujo.ver}>
      <EditorFlujo id={Number(id)} />
    </PermissionGuard>
  );
}
