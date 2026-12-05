"use client";

import { useState } from "react";
import { Alert, Box, Button, Card, CardContent, Chip, Step, StepLabel, Stepper, Table, TableBody, TableCell, TableHead, TableRow, Typography } from "@mui/material";
import { type ErrorFila, type InformeImportacion, useImportarAumenta2 } from "./api";
import { notifySuccess } from "@/utils/notify";

type Clave = "contactos" | "embudos" | "reglas";
const ARCHIVOS: { clave: Clave; titulo: string; ayuda: string }[] = [
  { clave: "contactos", titulo: "Contactos", ayuda: "Excel o CSV con nombre, teléfono, correo, etiquetas…" },
  { clave: "embudos", titulo: "Embudos", ayuda: "Columnas: embudo, etapa, orden, tipo_cierre" },
  { clave: "reglas", titulo: "Reglas / conocimiento", ayuda: "Columnas: tipo, nombre, contenido, estrategia, max_conversaciones" },
];
const RESUMEN: Record<string, string> = {
  creados: "Creados", actualizados: "Actualizados", omitidos: "Omitidos", tableros_creados: "Tableros creados",
  etapas_creadas: "Etapas creadas", etapas_actualizadas: "Etapas actualizadas", creadas: "Creadas", actualizadas: "Actualizadas",
};

function Informe({ informe }: { informe: InformeImportacion }) {
  const secciones = ARCHIVOS.map((a) => [a.titulo, informe[a.clave] as Record<string, unknown> | undefined] as const).filter(([, v]) => v);
  return (
    <Box sx={{ display: "grid", gap: 2 }}>
      {secciones.map(([titulo, r]) => {
        const errores = (r!.errores as ErrorFila[]) ?? [];
        return (
          <Card key={titulo} variant="outlined"><CardContent>
            <Typography sx={{ fontWeight: 700, mb: 1 }}>{titulo}</Typography>
            <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", mb: 1 }}>
              {Object.entries(r!).filter(([k]) => k !== "errores").map(([k, v]) => <Chip key={k} label={`${RESUMEN[k] ?? k}: ${String(v)}`} />)}
              <Chip color={errores.length ? "error" : "success"} label={`Errores: ${errores.length}`} />
            </Box>
            {errores.length > 0 && (
              <Table size="small">
                <TableHead><TableRow><TableCell width={80}>Fila</TableCell><TableCell>Error</TableCell></TableRow></TableHead>
                <TableBody>{errores.map((e, i) => <TableRow key={i}><TableCell>{String(e.fila ?? "—")}</TableCell><TableCell>{String(e.error ?? JSON.stringify(e))}</TableCell></TableRow>)}</TableBody>
              </Table>
            )}
          </CardContent></Card>
        );
      })}
    </Box>
  );
}

export function MigracionWizard() {
  const importar = useImportarAumenta2();
  const [archivos, setArchivos] = useState<Partial<Record<Clave, File>>>({});
  const [informe, setInforme] = useState<InformeImportacion | null>(null);
  const [hecho, setHecho] = useState(false);
  const paso = hecho ? 3 : informe ? 2 : Object.keys(archivos).length ? 1 : 0;
  const hayErrores = informe && ARCHIVOS.some((a) => ((informe[a.clave] as { errores?: unknown[] } | undefined)?.errores?.length ?? 0) > 0);

  const ejecutar = (dryRun: boolean) =>
    importar.mutate({ archivos, dryRun }, {
      onSuccess: (r) => { setInforme(r); if (!dryRun) { setHecho(true); notifySuccess("Importación confirmada."); } },
    });

  return (
    <Box sx={{ display: "grid", gap: 3 }}>
      <Stepper activeStep={paso} alternativeLabel>
        {["Subir archivos", "Simulación (dry-run)", "Revisar errores", "Confirmado"].map((l) => <Step key={l}><StepLabel>{l}</StepLabel></Step>)}
      </Stepper>
      <Box sx={{ display: "grid", gap: 1.5 }}>
        {ARCHIVOS.map((a) => (
          <Card key={a.clave} variant="outlined"><CardContent sx={{ display: "flex", alignItems: "center", gap: 2, flexWrap: "wrap" }}>
            <Box sx={{ flex: 1, minWidth: 220 }}>
              <Typography sx={{ fontWeight: 700 }}>{a.titulo}</Typography>
              <Typography variant="caption" color="text.secondary">{a.ayuda}</Typography>
            </Box>
            <Typography variant="body2">{archivos[a.clave]?.name ?? "Sin archivo"}</Typography>
            <Button component="label" size="small" variant="outlined" disabled={hecho}>
              Elegir
              <input hidden type="file" accept=".xlsx,.csv" onChange={(e) => { setArchivos((p) => ({ ...p, [a.clave]: e.target.files?.[0] })); setInforme(null); }} />
            </Button>
          </CardContent></Card>
        ))}
      </Box>
      <Box sx={{ display: "flex", gap: 1.5 }}>
        <Button variant="outlined" disabled={!Object.values(archivos).some(Boolean) || importar.isPending || hecho} onClick={() => ejecutar(true)}>
          {importar.isPending ? "Procesando…" : "Simular importación"}
        </Button>
        <Button variant="contained" color="success" disabled={!informe || !!hayErrores || importar.isPending || hecho} onClick={() => ejecutar(false)}>Confirmar importación</Button>
      </Box>
      {informe && (
        <>
          <Alert severity={hecho ? "success" : hayErrores ? "warning" : "info"}>
            {hecho ? "Datos importados." : hayErrores ? "La simulación encontró errores por fila: corrige los archivos y vuelve a simular. No se guardó nada." : "Simulación sin errores. No se guardó nada hasta que confirmes."}
          </Alert>
          <Informe informe={informe} />
        </>
      )}
    </Box>
  );
}
