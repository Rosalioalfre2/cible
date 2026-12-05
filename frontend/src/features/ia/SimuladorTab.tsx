"use client";

import { useState } from "react";
import { Alert, Box, Button, Chip, MenuItem, Skeleton, TextField, Typography } from "@mui/material";
import { Stack } from "./Stack";
import { Send } from "lucide-react";
import { apiClient } from "@/lib/api";
import { notifyError } from "@/utils/notify";
import { modelosDe, unwrap, useFunciones, useProveedores, usePrompts, type SimuladorSalida } from "./api";

export function SimuladorTab() {
  const { data: cat, isLoading } = useFunciones();
  const { data: provs } = useProveedores();
  const { data: prompts } = usePrompts();
  const [funcion, setFuncion] = useState("simulador");
  const [promptClave, setPromptClave] = useState("");
  const [vars, setVars] = useState("");
  const [prov, setProv] = useState("");
  const [modelo, setModelo] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [cargando, setCargando] = useState(false);
  const [salida, setSalida] = useState<SimuladorSalida | null>(null);

  if (isLoading) return <Skeleton variant="rounded" height={260} />;

  const enviar = async () => {
    setCargando(true);
    setSalida(null);
    try {
      // Variables: una por línea con formato clave=valor.
      const variables = Object.fromEntries(vars.split("\n").map((l) => l.split(/=(.*)/s)).filter((p) => p[0].trim()).map((p) => [p[0].trim(), (p[1] ?? "").trim()]));
      setSalida(await unwrap(apiClient.POST("/api/ia/simulador/", {
        body: { funcion: funcion as never, mensaje, variables, ...(promptClave ? { prompt_clave: promptClave } : {}), ...(prov && modelo ? { proveedor: +prov, modelo } : {}) },
      })));
    } catch (e) {
      notifyError(e, "El simulador no pudo responder.");
    } finally {
      setCargando(false);
    }
  };

  return (
    <Stack spacing={2} sx={{ maxWidth: 760 }}>
      <Typography variant="body2" color="text.secondary">Prueba una función con su ruta guardada, o fuerza un proveedor y modelo sin guardarlos.</Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
        <TextField select fullWidth label="Función" value={funcion} onChange={(e) => setFuncion(e.target.value)}>
          {cat?.funciones.map((f) => <MenuItem key={f.clave} value={f.clave}>{f.nombre}</MenuItem>)}
        </TextField>
        <TextField select fullWidth label="Prompt (opcional)" value={promptClave} onChange={(e) => setPromptClave(e.target.value)}>
          <MenuItem value="">Ninguno</MenuItem>
          {prompts?.filter((p) => p.activo).map((p) => <MenuItem key={p.id} value={p.clave}>{p.nombre}</MenuItem>)}
        </TextField>
      </Stack>
      {promptClave && <TextField multiline minRows={2} label="Variables del prompt (clave=valor, una por línea)" value={vars} onChange={(e) => setVars(e.target.value)} />}
      <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
        <TextField select fullWidth label="Proveedor (opcional)" value={prov} onChange={(e) => { setProv(e.target.value); setModelo(""); }}>
          <MenuItem value="">Usar la ruta de la función</MenuItem>
          {provs?.map((p) => <MenuItem key={p.id} value={String(p.id)}>{p.nombre}</MenuItem>)}
        </TextField>
        <TextField select fullWidth label="Modelo" disabled={!prov} value={modelo} onChange={(e) => setModelo(e.target.value)}>
          {modelosDe(provs?.find((p) => String(p.id) === prov)).map((m) => <MenuItem key={m} value={m}>{m}</MenuItem>)}
        </TextField>
      </Stack>
      <TextField multiline minRows={3} label="Mensaje" value={mensaje} onChange={(e) => setMensaje(e.target.value)} />
      <Box><Button variant="contained" startIcon={<Send size={16} />} disabled={cargando || !mensaje.trim() || (!!prov && !modelo)} onClick={enviar}>{cargando ? "Consultando…" : "Enviar"}</Button></Box>
      {cargando && <Skeleton variant="rounded" height={90} />}
      {salida && (
        <Alert severity="success" icon={false}>
          <Typography sx={{ whiteSpace: "pre-wrap", mb: 1 }}>{salida.respuesta}</Typography>
          <Stack direction="row" spacing={1} flexWrap="wrap">
            <Chip size="small" label={`${salida.proveedor} · ${salida.modelo}`} />
            <Chip size="small" label={`${salida.tokens_entrada} → ${salida.tokens_salida} tokens`} />
            <Chip size="small" label={`USD ${salida.costo_usd}`} />
            {salida.mock && <Chip size="small" color="warning" label="Mock" />}
            {salida.fallback_usado && <Chip size="small" color="warning" label="Se usó el respaldo" />}
          </Stack>
        </Alert>
      )}
    </Stack>
  );
}
