"use client";

import { useState } from "react";
import { Box, Button, Card, CardContent, Grid, Skeleton, TextField, Typography } from "@mui/material";
import { Download } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { notifyError } from "@/utils/notify";
import { type ReporteCSAT, type ReporteSLA, type ReporteTiempos, useReporte } from "./api";
import { fmtSeg } from "./estado";
import { TendenciaEncuestas } from "./TendenciaEncuestas";

function Kpi({ titulo, valor }: { titulo: string; valor: string }) {
  return (
    <Card variant="outlined"><CardContent>
      <Typography variant="caption" color="text.secondary">{titulo}</Typography>
      <Typography variant="h5" sx={{ fontWeight: 800 }}>{valor}</Typography>
    </CardContent></Card>
  );
}

function Panel({ titulo, cargando, children }: { titulo: string; cargando: boolean; children: React.ReactNode }) {
  return (
    <Card variant="outlined"><CardContent>
      <Typography sx={{ fontWeight: 700, mb: 1 }}>{titulo}</Typography>
      {cargando ? <Skeleton variant="rounded" height={260} /> : <Box sx={{ height: 260 }}>{children}</Box>}
    </CardContent></Card>
  );
}

export function ReportesView() {
  const [desde, setDesde] = useState("");
  const [hasta, setHasta] = useState("");
  const sla = useReporte<ReporteSLA>("sla", desde, hasta);
  const tiempos = useReporte<ReporteTiempos>("tiempos-respuesta", desde, hasta);
  const csat = useReporte<ReporteCSAT>("csat", desde, hasta);

  const datosSla = (sla.data?.por_departamento ?? []).map((d) => ({ nombre: d.nombre_departamento ?? "Sin área", Cumplidas: d.total - d.incumplidas, Incumplidas: d.incumplidas }));
  const datosTiempos = (tiempos.data?.por_asesor ?? []).map((a) => ({ nombre: a.asesor ?? "Sin asignar", minutos: Number(((a.primera_respuesta_promedio_seg ?? 0) / 60).toFixed(1)) }));
  const datosCsat = Object.entries(csat.data?.distribucion ?? {}).map(([p, n]) => ({ puntaje: `${p} ★`, Respuestas: n }));

  async function exportar() {
    try {
      const ExcelJS = (await import("exceljs")).default;
      const wb = new ExcelJS.Workbook();
      const hoja = (nombre: string, cols: string[], filas: (string | number)[][]) => {
        const ws = wb.addWorksheet(nombre);
        ws.addRow(cols).font = { bold: true };
        filas.forEach((f) => ws.addRow(f));
        ws.columns.forEach((c) => { c.width = 24; });
      };
      hoja("SLA", ["Área", "Total", "Incumplidas", "Cumplidas"], (sla.data?.por_departamento ?? []).map((d) => [d.nombre_departamento ?? "Sin área", d.total, d.incumplidas, d.total - d.incumplidas]));
      hoja("Tiempos de respuesta", ["Asesor", "Conversaciones", "1ª respuesta promedio (s)"], (tiempos.data?.por_asesor ?? []).map((a) => [a.asesor ?? "Sin asignar", a.conversaciones, a.primera_respuesta_promedio_seg ?? ""]));
      hoja("CSAT", ["Puntaje", "Respuestas"], datosCsat.map((d) => [d.puntaje, d.Respuestas]));
      const buf = await wb.xlsx.writeBuffer();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([buf], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
      a.download = `reportes_${desde || "inicio"}_${hasta || "hoy"}.xlsx`;
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (e) {
      notifyError(e, "No se pudo generar el Excel.");
    }
  }

  const listo = sla.data && tiempos.data && csat.data;
  return (
    <Box>
      <Box sx={{ display: "flex", gap: 1.5, mb: 3, flexWrap: "wrap", alignItems: "center" }}>
        <TextField size="small" type="date" label="Desde" value={desde} onChange={(e) => setDesde(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
        <TextField size="small" type="date" label="Hasta" value={hasta} onChange={(e) => setHasta(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
        <Button variant="outlined" startIcon={<Download size={16} />} disabled={!listo} onClick={exportar}>Exportar Excel</Button>
      </Box>
      <Grid container spacing={2} sx={{ mb: 2 }}>
        <Grid size={{ xs: 12, sm: 3 }}><Kpi titulo="Cumplimiento SLA" valor={sla.data?.cumplimiento_pct != null ? `${sla.data.cumplimiento_pct}%` : "—"} /></Grid>
        <Grid size={{ xs: 12, sm: 3 }}><Kpi titulo="Conversaciones" valor={String(sla.data?.total ?? "—")} /></Grid>
        <Grid size={{ xs: 12, sm: 3 }}><Kpi titulo="1ª respuesta promedio" valor={fmtSeg(tiempos.data?.primera_respuesta_promedio_seg)} /></Grid>
        <Grid size={{ xs: 12, sm: 3 }}><Kpi titulo="CSAT promedio" valor={csat.data?.promedio != null ? `${csat.data.promedio} / 5` : "—"} /></Grid>
      </Grid>
      <Grid container spacing={2}>
        <Grid size={{ xs: 12, md: 6 }}>
          <Panel titulo="SLA por área" cargando={sla.isLoading}>
            <ResponsiveContainer><BarChart data={datosSla}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="nombre" /><YAxis allowDecimals={false} /><Tooltip /><Legend />
              <Bar dataKey="Cumplidas" stackId="a" fill="#2e7d32" /><Bar dataKey="Incumplidas" stackId="a" fill="#d32f2f" /></BarChart></ResponsiveContainer>
          </Panel>
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <Panel titulo="Primera respuesta por asesor (min)" cargando={tiempos.isLoading}>
            <ResponsiveContainer><BarChart data={datosTiempos}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="nombre" /><YAxis /><Tooltip /><Bar dataKey="minutos" name="Minutos" fill="#1976d2" /></BarChart></ResponsiveContainer>
          </Panel>
        </Grid>
        <Grid size={{ xs: 12 }}>
          <Panel titulo={`Distribución CSAT (${csat.data?.respuestas ?? 0} respuestas)`} cargando={csat.isLoading}>
            <ResponsiveContainer><BarChart data={datosCsat}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="puntaje" /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="Respuestas" fill="#ed6c02" /></BarChart></ResponsiveContainer>
          </Panel>
        </Grid>
        <Grid size={{ xs: 12 }}><TendenciaEncuestas desde={desde} hasta={hasta} /></Grid>
      </Grid>
    </Box>
  );
}
