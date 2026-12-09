"use client";

import { useState } from "react";
import { Alert, Box, Card, CardContent, MenuItem, Skeleton, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from "@mui/material";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { parseApiError } from "@/utils/apiError";
import { formatDate } from "@/utils/format";
import { type TipoEncuesta, useTendenciaEncuestas } from "./api";

const COLORES = ["#1976d2", "#2e7d32", "#ed6c02", "#9c27b0", "#d32f2f", "#0288d1"];

export function TendenciaEncuestas({ desde, hasta }: { desde: string; hasta: string }) {
  const [tipo, setTipo] = useState<TipoEncuesta>("csat");
  const [agrupar, setAgrupar] = useState<"semana" | "mes">("semana");
  const { data, isLoading, error } = useTendenciaEncuestas(tipo, agrupar, desde, hasta);
  const periodos = data?.por_periodo.map((p) => p.periodo) ?? [];
  const asesores = data?.por_asesor ?? [];
  const nombre = (a: string | null) => a ?? "Sin asignar";
  const filas = periodos.map((p) => ({
    periodo: formatDate(p),
    General: data?.por_periodo.find((x) => x.periodo === p)?.valor ?? null,
    ...Object.fromEntries(asesores.map((a) => [nombre(a.asesor), a.serie.find((x) => x.periodo === p)?.valor ?? null])),
  }));
  const unidad = tipo === "nps" ? "NPS (−100 a 100)" : "CSAT promedio (1 a 5)";

  return (
    <Card variant="outlined"><CardContent>
      <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap", mb: 2 }}>
        <Typography sx={{ fontWeight: 700, mr: "auto" }}>Tendencia de {unidad} por periodo y asesor</Typography>
        <TextField select size="small" label="Encuesta" value={tipo} onChange={(e) => setTipo(e.target.value as TipoEncuesta)} sx={{ minWidth: 110 }}>
          <MenuItem value="csat">CSAT</MenuItem><MenuItem value="nps">NPS</MenuItem>
        </TextField>
        <TextField select size="small" label="Periodo" value={agrupar} onChange={(e) => setAgrupar(e.target.value as "semana" | "mes")} sx={{ minWidth: 110 }}>
          <MenuItem value="semana">Semana</MenuItem><MenuItem value="mes">Mes</MenuItem>
        </TextField>
      </Box>
      {isLoading ? <Skeleton variant="rounded" height={300} /> : error ? <Alert severity="error">{parseApiError(error).message}</Alert> : !filas.length ? (
        <Typography color="text.secondary">Sin respuestas en el rango elegido.</Typography>
      ) : (
        <>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            General: {data!.general.valor ?? "—"} con {data!.general.respuestas} respuestas.
          </Typography>
          <Box sx={{ height: 300 }}>
            <ResponsiveContainer>
              <LineChart data={filas}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="periodo" /><YAxis domain={tipo === "nps" ? [-100, 100] : [1, 5]} /><Tooltip /><Legend />
                <Line type="monotone" dataKey="General" stroke="#555" strokeWidth={3} connectNulls />
                {asesores.map((a, i) => <Line key={nombre(a.asesor)} type="monotone" dataKey={nombre(a.asesor)} stroke={COLORES[i % COLORES.length]} connectNulls />)}
              </LineChart>
            </ResponsiveContainer>
          </Box>
          <Table size="small" sx={{ mt: 2 }}>
            <TableHead><TableRow><TableCell>Asesor</TableCell><TableCell align="right">Respuestas</TableCell><TableCell align="right">{tipo === "nps" ? "NPS" : "Promedio"}</TableCell></TableRow></TableHead>
            <TableBody>
              {asesores.map((a) => <TableRow key={nombre(a.asesor)}><TableCell>{nombre(a.asesor)}</TableCell><TableCell align="right">{a.respuestas}</TableCell><TableCell align="right">{a.valor ?? "—"}</TableCell></TableRow>)}
            </TableBody>
          </Table>
        </>
      )}
    </CardContent></Card>
  );
}
