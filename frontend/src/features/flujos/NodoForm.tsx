"use client";

import { Box, Button, Checkbox, FormControlLabel, IconButton, MenuItem, TextField, Typography } from "@mui/material";
import { Plus, Trash2 } from "lucide-react";
import { Stack } from "./Stack";
import { opcionesDe } from "./nodos";
import { useAreas, type Catalogo, type FNode, type NodoData } from "./api";

const DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];

export function NodoForm({ nodo, catalogo, onChange, onDelete, editable }: {
  nodo: FNode; catalogo: Catalogo; onChange: (data: NodoData) => void; onDelete: () => void; editable: boolean;
}) {
  const { data: areas } = useAreas();
  const d = nodo.data;
  const tipo = nodo.type ?? "";
  const set = (k: string, v: unknown) => onChange({ ...d, [k]: v });
  const txt = (k: string, label: string, multiline = false) => (
    <TextField key={k} size="small" fullWidth label={label} multiline={multiline} minRows={multiline ? 3 : undefined}
      value={(d[k] as string | number | undefined) ?? ""} disabled={!editable} onChange={(e) => set(k, e.target.value)} />
  );
  const num = (k: string, label: string) => (
    <TextField key={k} size="small" fullWidth type="number" label={label} slotProps={{ htmlInput: { min: 0 } }}
      value={(d[k] as number | undefined) ?? ""} disabled={!editable} onChange={(e) => set(k, e.target.value === "" ? undefined : Number(e.target.value))} />
  );
  const sel = (k: string, label: string, opts: { v: string | number; l: string }[]) => (
    <TextField key={k} select size="small" fullWidth label={label} value={(d[k] as string | number | undefined) ?? ""} disabled={!editable} onChange={(e) => set(k, e.target.value)}>
      {opts.map((o) => <MenuItem key={o.v} value={o.v}>{o.l}</MenuItem>)}
    </TextField>
  );
  const ops = opcionesDe(d);
  const dias = (d.dias as number[] | undefined) ?? [];

  return (
    <Stack spacing={1.5}>
      <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>{catalogo.nodos.find((n) => n.tipo === tipo)?.nombre ?? tipo} <small>({nodo.id})</small></Typography>
      {tipo === "trigger" && (
        <>
          {sel("tipo", "Disparador", catalogo.triggers.map((t) => ({ v: t, l: t.replace("_", " ") })))}
          {d.tipo === "palabra_clave" && (
            <TextField size="small" fullWidth label="Palabras clave (separadas por coma)" disabled={!editable}
              value={Array.isArray(d.palabras) ? (d.palabras as string[]).join(", ") : ""}
              onChange={(e) => set("palabras", e.target.value.split(",").map((p) => p.trim()).filter(Boolean))} />
          )}
          {d.tipo === "horario" && (
            <>
              <Stack direction="row" spacing={1}>
                <TextField size="small" type="time" label="Desde" value={(d.desde as string) ?? "00:00"} disabled={!editable} onChange={(e) => set("desde", e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
                <TextField size="small" type="time" label="Hasta" value={(d.hasta as string) ?? "23:59"} disabled={!editable} onChange={(e) => set("hasta", e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
              </Stack>
              <Box>
                {DIAS.map((n, i) => (
                  <FormControlLabel key={n} label={n} control={<Checkbox size="small" disabled={!editable} checked={dias.includes(i)}
                    onChange={(_, c) => set("dias", c ? [...dias, i].sort() : dias.filter((x) => x !== i))} />} />
                ))}
                <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>Sin días marcados = todos los días.</Typography>
              </Box>
            </>
          )}
        </>
      )}
      {tipo === "mensaje" && txt("texto", "Texto del mensaje", true)}
      {tipo === "menu" && (
        <>
          {txt("texto", "Texto del menú", true)}
          {ops.map((o, i) => (
            <Stack key={i} direction="row" spacing={1} alignItems="center">
              <TextField size="small" label="Id" sx={{ width: 80 }} value={o.id} disabled={!editable}
                onChange={(e) => set("opciones", ops.map((x, j) => (j === i ? { ...x, id: e.target.value } : x)))} />
              <TextField size="small" label="Título" value={o.titulo} disabled={!editable}
                onChange={(e) => set("opciones", ops.map((x, j) => (j === i ? { ...x, titulo: e.target.value } : x)))} />
              {editable && <IconButton size="small" onClick={() => set("opciones", ops.filter((_, j) => j !== i))}><Trash2 size={15} /></IconButton>}
            </Stack>
          ))}
          {editable && <Button size="small" startIcon={<Plus size={14} />} onClick={() => set("opciones", [...ops, { id: String(ops.length + 1), titulo: "" }])}>Agregar opción</Button>}
          {num("reintentos", "Reintentos (por defecto 2)")}
        </>
      )}
      {tipo === "condicion" && (
        <>
          {txt("variable", "Variable")}
          {sel("operador", "Operador", catalogo.operadores.map((o) => ({ v: o, l: o })))}
          {d.operador !== "existe" && txt("valor", "Valor")}
        </>
      )}
      {tipo === "espera" && <Stack direction="row" spacing={1}>{num("minutos", "Minutos")}{num("segundos", "Segundos")}</Stack>}
      {tipo === "captura" && (
        <>
          {txt("variable", "Guardar en variable")}
          {txt("pregunta", "Pregunta", true)}
          {sel("validacion", "Validación", catalogo.validaciones_captura.map((v) => ({ v, l: v })))}
          {txt("mensaje_error", "Mensaje de error")}
          {num("reintentos", "Reintentos (por defecto 2)")}
        </>
      )}
      {tipo === "etiqueta" && txt("etiqueta", "Etiqueta")}
      {tipo === "derivar" && (
        <>
          {sel("area_id", "Área destino", (areas ?? []).map((a) => ({ v: a.id, l: a.nombre })))}
          {txt("mensaje", "Mensaje de derivación", true)}
        </>
      )}
      <Typography variant="caption" color="text.secondary">Puedes insertar variables en los textos con {"{{variable}}"}.</Typography>
      {editable && tipo !== "" && <Button color="error" size="small" startIcon={<Trash2 size={14} />} onClick={onDelete}>Eliminar nodo</Button>}
    </Stack>
  );
}
