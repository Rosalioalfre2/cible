"use client";

import { useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, IconButton, MenuItem, Skeleton, Switch, TextField, Tooltip, Typography } from "@mui/material";
import { Stack } from "./Stack";
import { FlaskConical, Pencil, Plus, Trash2 } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { notifyError, notifySuccess } from "@/utils/notify";
import { parseApiError } from "@/utils/apiError";
import { modelosDe, unwrap, useAccion, useFunciones, useProveedores, type Proveedor } from "./api";

const esquema = z.object({
  nombre: z.string().trim().min(1, "El nombre es obligatorio.").max(80),
  tipo: z.string().min(1, "Elige un tipo."),
  base_url: z.string().trim(),
  api_key: z.string(),
  modelos: z.string().trim().min(1, "Indica al menos un modelo."),
  activo: z.boolean(),
}).refine((v) => v.tipo !== "openai_compatible" || /^https?:\/\//.test(v.base_url), {
  path: ["base_url"], message: "Un proveedor OpenAI-compatible requiere URL base (http/https).",
});
type Form = z.infer<typeof esquema>;

const parseModelos = (t: string) => [...new Set(t.split(/[\n,]/).map((m) => m.trim()).filter(Boolean))];

function ProveedorDialog({ prov, onClose }: { prov: Proveedor | null; onClose: () => void }) {
  const { data: cat } = useFunciones();
  const precios = (prov?.precios ?? {}) as Record<string, { entrada?: number; salida?: number }>;
  const { register, handleSubmit, control, setError, formState: { errors } } = useForm<Form>({
    resolver: zodResolver(esquema),
    defaultValues: {
      nombre: prov?.nombre ?? "", tipo: prov?.tipo ?? "", base_url: (prov?.base_url as string) ?? "",
      api_key: "", modelos: modelosDe(prov ?? undefined).join("\n"), activo: prov?.activo ?? true,
    },
  });
  // Estado aparte: los nombres de modelo llevan puntos ("gpt-4.1") y romperían las rutas de RHF.
  const [precioTxt, setPrecioTxt] = useState<Record<string, { entrada: string; salida: string }>>(() =>
    Object.fromEntries(Object.entries(precios).map(([m, p]) => [m, { entrada: String(p.entrada ?? ""), salida: String(p.salida ?? "") }])));
  const setPrecio = (m: string, k: "entrada" | "salida", v: string) =>
    setPrecioTxt((s) => ({ ...s, [m]: { ...(s[m] ?? { entrada: "", salida: "" }), [k]: v } }));
  const modelosTxt = useWatch({ control, name: "modelos" });
  const tipo = useWatch({ control, name: "tipo" });
  const guardar = useAccion(async (v: Form) => {
    const modelos = parseModelos(v.modelos);
    const body = {
      nombre: v.nombre, tipo: v.tipo as never, base_url: v.base_url, modelos, activo: v.activo,
      precios: Object.fromEntries(modelos.map((m) => [m, {
        entrada: Number(precioTxt[m]?.entrada || 0), salida: Number(precioTxt[m]?.salida || 0),
      }])),
      // Vacío = conservar la clave guardada.
      ...(v.api_key ? { api_key: v.api_key } : {}),
    };
    return prov
      ? unwrap(apiClient.PATCH("/api/ia/proveedores/{id}/", { params: { path: { id: prov.id } }, body }))
      : unwrap(apiClient.POST("/api/ia/proveedores/", { body }));
  }, { ok: "Proveedor guardado.", error: "No se pudo guardar el proveedor.", invalidar: ["proveedores", "consumo"] });

  const enviar = handleSubmit((v) =>
    guardar.mutate(v, {
      onSuccess: onClose,
      onError: (e) => {
        const { fieldErrors } = parseApiError(e);
        Object.entries(fieldErrors).forEach(([k, m]) => k in v && setError(k as keyof Form, { message: m[0] }));
      },
    }),
  );

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <form onSubmit={enviar}>
        <DialogTitle>{prov ? "Editar proveedor" : "Nuevo proveedor"}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <TextField label="Nombre" {...register("nombre")} error={!!errors.nombre} helperText={errors.nombre?.message} />
            <Controller control={control} name="tipo" render={({ field }) => (
              <TextField select label="Tipo" {...field} error={!!errors.tipo} helperText={errors.tipo?.message}>
                {(cat?.tipos_proveedor ?? []).map((t) => <MenuItem key={t.clave} value={t.clave}>{t.nombre}</MenuItem>)}
              </TextField>
            )} />
            {(tipo === "openai_compatible" || prov?.base_url) && (
              <TextField label="URL base" placeholder="https://…/v1" {...register("base_url")} error={!!errors.base_url} helperText={errors.base_url?.message} />
            )}
            <TextField
              label="API key" type="password" autoComplete="off" {...register("api_key")}
              placeholder={prov?.api_key_mascara || ""} error={!!errors.api_key}
              helperText={prov ? "Déjala vacía para conservar la clave actual. Sin clave el proveedor funciona en modo mock." : "Sin clave el proveedor funciona en modo mock."}
            />
            <TextField label="Modelos (uno por línea o separados por coma)" multiline minRows={2} {...register("modelos")} error={!!errors.modelos} helperText={errors.modelos?.message} />
            {parseModelos(modelosTxt).map((m) => (
              <Stack key={m} direction="row" spacing={1} alignItems="center">
                <Typography variant="body2" sx={{ width: 150, flexShrink: 0 }} noWrap title={m}>{m}</Typography>
                <TextField size="small" type="number" label="USD / 1M entrada" slotProps={{ htmlInput: { step: "any", min: 0 } }} value={precioTxt[m]?.entrada ?? ""} onChange={(e) => setPrecio(m, "entrada", e.target.value)} />
                <TextField size="small" type="number" label="USD / 1M salida" slotProps={{ htmlInput: { step: "any", min: 0 } }} value={precioTxt[m]?.salida ?? ""} onChange={(e) => setPrecio(m, "salida", e.target.value)} />
              </Stack>
            ))}
            <Controller control={control} name="activo" render={({ field }) => (
              <FormControlLabel control={<Switch checked={field.value} onChange={field.onChange} />} label="Activo" />
            )} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancelar</Button>
          <Button type="submit" variant="contained" disabled={guardar.isPending}>Guardar</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

export function ProveedoresTab() {
  const { data, isLoading } = useProveedores();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.ia.proveedor.gestionar);
  const [editando, setEditando] = useState<Proveedor | "nuevo" | null>(null);
  const [probando, setProbando] = useState<number | null>(null);

  const eliminar = useAccion((id: number) => unwrap(apiClient.DELETE("/api/ia/proveedores/{id}/", { params: { path: { id } } })),
    { ok: "Proveedor eliminado.", error: "No se pudo eliminar el proveedor.", invalidar: ["proveedores", "rutas", "consumo"] });

  const probar = async (p: Proveedor) => {
    setProbando(p.id);
    try {
      const r = await unwrap(apiClient.POST("/api/ia/proveedores/{id}/probar/", { params: { path: { id: p.id } } }));
      notifySuccess(`${p.nombre}: ${r.mock ? "modo mock · " : ""}${r.modelo} respondió «${r.respuesta.slice(0, 60)}» (${r.tokens_entrada + r.tokens_salida} tokens, USD ${r.costo_usd}).`);
    } catch (e) {
      notifyError(e, "La prueba del proveedor falló.");
    } finally {
      setProbando(null);
    }
  };

  if (isLoading) return <Skeleton variant="rounded" height={180} />;
  return (
    <Box>
      <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
        <Typography variant="body2" color="text.secondary">Las claves se guardan cifradas y nunca se vuelven a mostrar completas.</Typography>
        {puede && <Button variant="contained" startIcon={<Plus size={16} />} onClick={() => setEditando("nuevo")}>Nuevo proveedor</Button>}
      </Stack>
      {!data?.length && <Typography color="text.secondary">Aún no hay proveedores configurados.</Typography>}
      <Stack spacing={1.5}>
        {data?.map((p) => (
          <Stack key={p.id} direction={{ xs: "column", sm: "row" }} spacing={1.5} alignItems={{ sm: "center" }}
            sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Typography sx={{ fontWeight: 700 }}>{p.nombre} <Chip size="small" label={p.tipo} sx={{ ml: 1 }} /></Typography>
              <Typography variant="body2" color="text.secondary" noWrap>
                Modelos: {modelosDe(p).join(", ") || "—"} · Clave: <code>{p.api_key_mascara || "sin clave"}</code>
              </Typography>
            </Box>
            {p.modo_mock && <Chip size="small" color="warning" label="Modo mock" />}
            <Chip size="small" color={p.activo ? "success" : "default"} label={p.activo ? "Activo" : "Inactivo"} />
            {puede && (
              <Stack direction="row">
                <Tooltip title="Probar conexión"><span><IconButton disabled={probando === p.id} onClick={() => probar(p)}><FlaskConical size={17} /></IconButton></span></Tooltip>
                <Tooltip title="Editar"><IconButton onClick={() => setEditando(p)}><Pencil size={17} /></IconButton></Tooltip>
                <Tooltip title="Eliminar"><IconButton color="error" onClick={() => confirm(`¿Eliminar «${p.nombre}»? Se borrarán sus rutas.`) && eliminar.mutate(p.id)}><Trash2 size={17} /></IconButton></Tooltip>
              </Stack>
            )}
          </Stack>
        ))}
      </Stack>
      {editando && <ProveedorDialog key={editando === "nuevo" ? "n" : editando.id} prov={editando === "nuevo" ? null : editando} onClose={() => setEditando(null)} />}
    </Box>
  );
}
