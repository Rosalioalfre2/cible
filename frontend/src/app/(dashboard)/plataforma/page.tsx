"use client";

import { PlataformaGuard } from "@/features/plataforma/components/PlataformaGuard";
import { OrganizacionesView } from "@/features/plataforma/components/OrganizacionesView";

export default function PlataformaPage() {
  return (
    <PlataformaGuard>
      <OrganizacionesView />
    </PlataformaGuard>
  );
}
