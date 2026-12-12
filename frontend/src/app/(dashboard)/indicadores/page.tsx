"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  LinearProgress,
  Skeleton,
  Stack,
  Typography,
} from "@mui/material";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { getIndicadores } from "@/features/crm/api";
import type { IndicadorTablero } from "@/features/crm/types";
import { parseApiError } from "@/utils/apiError";
import { formatDateTime } from "@/utils/format";
import { PERMISOS } from "@/utils/permisos";

function Semaforo({ t }: { t: IndicadorTablero }) {
  return (
    <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap", rowGap: 1 }}>
      <Chip size="small" color="error" label={`Vencidas: ${t.actividades_vencidas}`} />
      <Chip size="small" color="warning" label={`Para hoy: ${t.actividades_hoy}`} />
      <Chip size="small" color="success" label={`Al día: ${t.actividades_futuras}`} />
      <Chip
        size="small"
        variant="outlined"
        color={t.casos_sin_actividad > 0 ? "warning" : "default"}
        label={`Abiertos sin próxima acción: ${t.casos_sin_actividad}`}
      />
    </Stack>
  );
}

function Cifra({ label, valor }: { label: string; valor: number }) {
  return (
    <Box sx={{ minWidth: 110 }}>
      <Typography variant="h5" sx={{ fontWeight: 800 }}>{valor}</Typography>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
    </Box>
  );
}

function TarjetaTablero({ t }: { t: IndicadorTablero }) {
  const max = Math.max(1, ...t.etapas.map((e) => e.cantidad));
  const estado =
    t.actividades_vencidas > 0 ? "Rojo: hay seguimientos vencidos" :
    t.actividades_hoy > 0 || t.casos_sin_actividad > 0 ? "Amarillo: revisar hoy" :
    "Verde: al día";
  const colorEstado = t.actividades_vencidas > 0 ? "error" : t.actividades_hoy > 0 || t.casos_sin_actividad > 0 ? "warning" : "success";

  return (
    <Card variant="outlined" sx={{ borderLeft: 6, borderLeftColor: t.color }}>
      <CardContent>
        <Stack direction={{ xs: "column", sm: "row" }} sx={{ justifyContent: "space-between", alignItems: { sm: "center" }, mb: 2, gap: 1 }}>
          <Typography variant="h6" sx={{ fontWeight: 700 }}>{t.nombre}</Typography>
          <Chip color={colorEstado} label={estado} />
        </Stack>
        <Stack direction="row" spacing={3} sx={{ mb: 2, flexWrap: "wrap", rowGap: 2 }}>
          <Cifra label="Total de casos" valor={t.total_casos} />
          <Cifra label="Abiertos" valor={t.abiertos} />
          <Cifra label="Cerrados con éxito" valor={t.cerrados_exitosos} />
          <Cifra label="Descartados" valor={t.cerrados_descartados} />
        </Stack>
        <Semaforo t={t} />
        <Box sx={{ mt: 2 }}>
          {t.etapas.map((e) => (
            <Box key={e.id} sx={{ mb: 1 }}>
              <Stack direction="row" sx={{ justifyContent: "space-between" }}>
                <Typography variant="body2">{e.nombre}</Typography>
                <Typography variant="body2" sx={{ fontWeight: 700 }}>{e.cantidad}</Typography>
              </Stack>
              <LinearProgress
                variant="determinate"
                value={(e.cantidad / max) * 100}
                sx={{ height: 8, borderRadius: 4, bgcolor: "action.hover", "& .MuiLinearProgress-bar": { bgcolor: e.color } }}
              />
            </Box>
          ))}
        </Box>
        <Button component={Link} href="/seguimiento" size="small" sx={{ mt: 1 }}>
          Abrir tablero de seguimiento
        </Button>
      </CardContent>
    </Card>
  );
}

export default function IndicadoresPage() {
  const query = useQuery({ queryKey: ["crm", "indicadores"], queryFn: getIndicadores });
  const tableros = query.data ?? [];

  return (
    <PermissionGuard permission={PERMISOS.seguimiento.caso.ver}>
      <Box sx={{ maxWidth: 1100, mx: "auto" }}>
        <Typography variant="h5" sx={{ fontWeight: 800, mb: 0.5 }}>Indicadores</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
          Casos por tablero y etapa, y semáforo de seguimientos: rojo (vencidos), amarillo (para hoy o sin próxima acción) y verde (al día).
          {query.dataUpdatedAt ? ` Actualizado: ${formatDateTime(new Date(query.dataUpdatedAt))}.` : ""}
        </Typography>

        {query.isLoading && (
          <Stack spacing={2}>
            {[0, 1, 2].map((i) => <Skeleton key={i} variant="rounded" height={220} />)}
          </Stack>
        )}

        {query.isError && (
          <Alert severity="error" action={<Button color="inherit" onClick={() => query.refetch()}>Reintentar</Button>}>
            {parseApiError(query.error, "No se pudieron cargar los indicadores.").message}
          </Alert>
        )}

        {query.isSuccess && tableros.length === 0 && (
          <Alert severity="info">No hay tableros activos. Crea uno en el Tablero de Seguimiento.</Alert>
        )}

        <Stack spacing={2}>
          {tableros.map((t) => <TarjetaTablero key={t.id} t={t} />)}
        </Stack>
      </Box>
    </PermissionGuard>
  );
}
