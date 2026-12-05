"use client";

import { useState } from "react";
import Link from "next/link";
import { Alert, Box, Button, Skeleton, Typography } from "@mui/material";
import { ArrowLeft } from "lucide-react";
import { Lienzo } from "./Lienzo";
import { useCatalogo, useFlujo, useVersion, useVersiones } from "./api";

export function EditorFlujo({ id }: { id: number }) {
  const { data: flujo, isLoading: l1, error } = useFlujo(id);
  const { data: versiones, isLoading: l2 } = useVersiones(id);
  const { data: catalogo, isLoading: l3 } = useCatalogo();
  const [elegida, setElegida] = useState<number>();
  // Por defecto: la versión activa, o la más reciente si aún no hay ninguna publicada.
  const numero = elegida ?? (flujo?.version_activa_numero || Math.max(0, ...(versiones ?? []).map((v) => v.numero ?? 0)) || undefined);
  const { data: version, isLoading: l4 } = useVersion(id, flujo && versiones ? numero : undefined);

  return (
    <Box>
      <Button component={Link} href="/flujos" size="small" startIcon={<ArrowLeft size={15} />} sx={{ mb: 1 }}>Flujos</Button>
      {error ? <Alert severity="error">No se pudo cargar el flujo.</Alert> : (
        <>
          <Typography variant="h5" sx={{ fontWeight: 800 }}>{flujo?.nombre ?? <Skeleton width={240} />}</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>{flujo?.descripcion}</Typography>
          {(l1 || l2 || l3 || l4 || !flujo || !versiones || !catalogo || !version)
            ? <Skeleton variant="rounded" height={480} />
            : <Lienzo key={`${version.id}`} flujo={flujo} catalogo={catalogo} versiones={versiones} version={version} onVersion={setElegida} />}
        </>
      )}
    </Box>
  );
}
