"use client";

import { useEffect } from "react";
import { Handle, Position, useUpdateNodeInternals, type NodeProps } from "@xyflow/react";
import { Box, Typography } from "@mui/material";
import type { FNode } from "./api";

export const COLORES: Record<string, string> = {
  trigger: "#0d9488", mensaje: "#2563eb", menu: "#7c3aed", condicion: "#d97706",
  espera: "#64748b", captura: "#0891b2", etiqueta: "#db2777", derivar: "#dc2626",
};

type Opcion = { id: string; titulo: string };
export const opcionesDe = (d: Record<string, unknown>): Opcion[] => (Array.isArray(d.opciones) ? (d.opciones as Opcion[]) : []);

/** Resumen corto del contenido del nodo. */
function resumen(tipo: string, d: Record<string, unknown>): string {
  const s = (k: string) => (d[k] === undefined || d[k] === null ? "" : String(d[k]));
  switch (tipo) {
    case "trigger": return s("tipo") + (Array.isArray(d.palabras) && d.palabras.length ? `: ${d.palabras.join(", ")}` : "");
    case "mensaje": return s("texto");
    case "menu": return s("texto");
    case "condicion": return `${s("variable")} ${s("operador")} ${s("valor")}`;
    case "espera": return `${s("minutos") || 0} min ${s("segundos") || 0} s`;
    case "captura": return `${s("variable")}: ${s("pregunta")}`;
    case "etiqueta": return s("etiqueta");
    case "derivar": return s("mensaje") || `Área ${s("area_id")}`;
    default: return "";
  }
}

/** Un único componente para todos los tipos: lo que cambia son los handles de salida. */
export function crearNodoTipos(tipos: { tipo: string; nombre: string; handles: string[] }[]) {
  const nombres = Object.fromEntries(tipos.map((t) => [t.tipo, t.nombre]));
  function Nodo({ id, type, data, selected }: NodeProps<FNode>) {
    const update = useUpdateNodeInternals();
    const tipo = type ?? "";
    const ops = tipo === "menu" ? opcionesDe(data) : [];
    const salidas = tipo === "menu" ? [...ops.map((o) => o.id), "sin_respuesta"] : tipo === "condicion" ? ["si", "no"] : [null];
    const clave = salidas.join("|");
    useEffect(() => { update(id); }, [id, clave, update]);
    return (
      <Box sx={{ minWidth: 190, maxWidth: 240, bgcolor: "background.paper", border: 2, borderColor: selected ? "primary.main" : COLORES[tipo] ?? "divider", borderRadius: 2, boxShadow: 2, overflow: "visible" }}>
        {tipo !== "trigger" && <Handle type="target" position={Position.Top} />}
        <Box sx={{ px: 1.5, py: 0.5, bgcolor: COLORES[tipo], color: "#fff", borderRadius: "6px 6px 0 0", fontSize: 12, fontWeight: 700 }}>{nombres[tipo] ?? tipo}</Box>
        <Typography variant="body2" sx={{ px: 1.5, py: 1, wordBreak: "break-word", pb: salidas.length > 1 ? 3 : 1 }}>
          {resumen(tipo, data).slice(0, 90) || <i>Sin configurar</i>}
        </Typography>
        {salidas.map((h, i) => (
          <Handle key={h ?? "out"} id={h ?? undefined} type="source" position={Position.Bottom}
            style={salidas.length > 1 ? { left: `${((i + 1) * 100) / (salidas.length + 1)}%` } : undefined}>
            {salidas.length > 1 && (
              <span style={{ position: "absolute", top: 8, left: "50%", transform: "translateX(-50%)", fontSize: 9, whiteSpace: "nowrap", pointerEvents: "none" }}>
                {tipo === "menu" && h !== "sin_respuesta" ? ops.find((o) => o.id === h)?.titulo?.slice(0, 10) || h : h}
              </span>
            )}
          </Handle>
        ))}
      </Box>
    );
  }
  return Object.fromEntries(tipos.map((t) => [t.tipo, Nodo]));
}
