"use client";

import { use } from "react";
import { PlataformaGuard } from "@/features/plataforma/components/PlataformaGuard";
import { OrganizacionDetalleView } from "@/features/plataforma/components/OrganizacionDetalleView";

export default function PlataformaOrganizacionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <PlataformaGuard>
      <OrganizacionDetalleView id={Number(id)} />
    </PlataformaGuard>
  );
}
