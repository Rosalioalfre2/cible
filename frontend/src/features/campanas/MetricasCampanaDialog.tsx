"use client";

import { Alert, Dialog, DialogContent, DialogTitle, Skeleton, Table, TableBody, TableCell, TableHead, TableRow, Typography } from "@mui/material";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { parseApiError } from "@/utils/apiError";
import { type Campana, useMetricasCampana } from "./api";

const COLUMNAS = [
  ["enviados", "Enviados", "#1976d2"], ["entregados", "Entregados", "#0288d1"],
  ["leidos", "Leídos", "#2e7d32"], ["respondidos", "Respondidos", "#9c27b0"], ["fallidos", "Fallidos", "#d32f2f"],
] as const;

export function MetricasCampanaDialog({ campana, onClose }: { campana: Campana | null; onClose: () => void }) {
  const { data, isLoading, error } = useMetricasCampana(campana?.id ?? null);
  const variantes = Object.keys(data?.por_variante ?? {}).sort();
  const hayAB = variantes.length > 1;
  // Con A/B se compara por variante; si no, una sola barra por métrica.
  const filas = hayAB ? variantes.map((v) => ({ nombre: `Variante ${v}`, ...data!.por_variante[v] })) : data ? [{ nombre: "Total", ...data.total }] : [];

  return (
    <Dialog open={!!campana} onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>Métricas: {campana?.nombre}</DialogTitle>
      <DialogContent>
        {isLoading ? <Skeleton variant="rounded" height={300} /> : error ? <Alert severity="error">{parseApiError(error).message}</Alert> : (
          <>
            <div style={{ height: 280 }}>
              <ResponsiveContainer>
                <BarChart data={filas}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="nombre" /><YAxis allowDecimals={false} /><Tooltip /><Legend />
                  {COLUMNAS.map(([k, l, c]) => <Bar key={k} dataKey={k} name={l} fill={c} />)}
                </BarChart>
              </ResponsiveContainer>
            </div>
            <Table size="small" sx={{ mt: 2 }}>
              <TableHead><TableRow><TableCell /> {COLUMNAS.map(([k, l]) => <TableCell key={k} align="right">{l}</TableCell>)}</TableRow></TableHead>
              <TableBody>
                {(hayAB ? filas : [{ nombre: "Total", ...data!.total }]).map((f) => (
                  <TableRow key={f.nombre}><TableCell>{f.nombre}</TableCell>{COLUMNAS.map(([k]) => <TableCell key={k} align="right">{f[k]}</TableCell>)}</TableRow>
                ))}
              </TableBody>
            </Table>
            <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1 }}>
              Los conteos son acumulativos: un mensaje leído cuenta también como entregado y enviado. Entregado/leído dependen del estado que reporta el canal (en modo captura no hay).
            </Typography>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
