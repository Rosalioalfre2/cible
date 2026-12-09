"use client";

import { useState } from "react";
import { Alert, Box, Button, Chip, Skeleton, TextField, Typography } from "@mui/material";
import { Play } from "lucide-react";
import { apiClient } from "@/lib/api";
import { notifyError } from "@/utils/notify";
import { Stack } from "./Stack";
import { unwrap, type Grafo, type Simulacion } from "./api";

const fmt = (e: Record<string, unknown>) =>
  Object.entries(e).filter(([k]) => k !== "evento").map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ");

export function SimuladorPanel({ flujoId, grafo }: { flujoId: number; grafo: () => Grafo }) {
  const [mensajes, setMensajes] = useState("");
  const [contexto, setContexto] = useState("");
  const [contacto, setContacto] = useState("");
  const [cargando, setCargando] = useState(false);
  const [res, setRes] = useState<Simulacion | null>(null);

  const simular = async () => {
    setCargando(true);
    setRes(null);
    try {
      // Contexto inicial: una variable por línea con formato clave=valor.
      const ctx = Object.fromEntries(contexto.split("\n").map((l) => l.split(/=(.*)/s)).filter((p) => p[0].trim()).map((p) => [p[0].trim(), (p[1] ?? "").trim()]));
      const g = grafo();
      const r = await unwrap(apiClient.POST("/api/flujos/flujos/{id}/simular/", {
        params: { path: { id: flujoId } },
        body: { grafo: { nodes: g.nodes.map(({ id, type, data, position }) => ({ id, type, data, position })), edges: g.edges.map(({ id, source, target, sourceHandle }) => ({ id, source, target, sourceHandle })) }, mensajes: mensajes.split("\n").map((m) => m.trim()).filter(Boolean), contexto: ctx, ...(contacto.trim() ? { contacto_id: Number(contacto) } : {}) },
      }));
      setRes(r as unknown as Simulacion);
    } catch (e) {
      notifyError(e, "No se pudo simular el flujo.");
    } finally {
      setCargando(false);
    }
  };

  return (
    <Stack spacing={1.5}>
      <Typography variant="body2" color="text.secondary">Simula el lienzo actual (aunque no esté guardado). No se envía ni guarda nada.</Typography>
      <TextField size="small" multiline minRows={3} label="Mensajes del contacto (uno por línea)" value={mensajes} onChange={(e) => setMensajes(e.target.value)} />
      <TextField size="small" multiline minRows={2} label="Variables iniciales (clave=valor)" value={contexto} onChange={(e) => setContexto(e.target.value)} />
      <TextField size="small" type="number" label="ID de contacto (opcional)" helperText="Carga las variables contacto.nombre, contacto.telefono, etc. Solo lectura." value={contacto} onChange={(e) => setContacto(e.target.value)} />
      <Box><Button variant="contained" size="small" startIcon={<Play size={14} />} disabled={cargando} onClick={simular}>{cargando ? "Simulando…" : "Simular"}</Button></Box>
      {cargando && <Skeleton variant="rounded" height={100} />}
      {res && (
        <Stack spacing={1}>
          <Alert severity={res.estado === "error" ? "error" : "success"} icon={false}>Estado final: <b>{res.estado}</b>{res.error ? ` — ${res.error}` : ""}</Alert>
          <Typography variant="caption">Recorrido nodo a nodo (variables al entrar a cada nodo):</Typography>
          {res.traza.map((t, i) => (
            <Typography key={i} variant="body2" sx={{ wordBreak: "break-word" }}>
              <Chip size="small" label={`${i + 1}. ${t.tipo}`} sx={{ mr: 0.5 }} />{t.nodo} · <span style={{ opacity: 0.7 }}>{JSON.stringify(t.variables ?? {})}</span>
            </Typography>
          ))}
          {res.pasos.map((p, i) => (
            <Box key={i} sx={{ p: 1, border: 1, borderColor: "divider", borderRadius: 1 }}>
              <Typography variant="caption" color="text.secondary">{p.entrada === null ? "Inicio del flujo" : `Contacto: «${p.entrada}»`} · {p.estado}</Typography>
              {p.eventos.map((e, j) => (
                <Typography key={j} variant="body2" sx={{ wordBreak: "break-word" }}><Chip size="small" label={String(e.evento)} sx={{ mr: 0.5 }} />{fmt(e)}</Typography>
              ))}
            </Box>
          ))}
          {Object.keys(res.variables).length > 0 && <Typography variant="caption">Variables: {JSON.stringify(res.variables)}</Typography>}
        </Stack>
      )}
    </Stack>
  );
}
