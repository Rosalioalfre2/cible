"use client";

import { useState } from "react";
import { Alert, Box, Button, LinearProgress, Skeleton, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from "@mui/material";
import { Stack } from "./Stack";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { formatDateTime } from "@/utils/format";
import { unwrap, useAccion, useConsumo, useProveedores, useUso, type Consumo, type Proveedor } from "./api";

function Barra({ titulo, c }: { titulo: string; c: Consumo["diario"] }) {
  const pct = c.porcentaje ?? 0;
  return (
    <Box sx={{ flex: 1 }}>
      <Typography variant="caption" color="text.secondary">
        {titulo}: USD {c.gasto_usd}{c.tope_usd ? ` de ${c.tope_usd} (${c.porcentaje}%)` : " · sin tope"}
      </Typography>
      <LinearProgress variant="determinate" value={Math.min(pct, 100)} color={pct >= 100 ? "error" : pct >= 80 ? "warning" : "primary"} sx={{ height: 8, borderRadius: 4 }} />
    </Box>
  );
}

function Fila({ p, c, puede }: { p: Proveedor; c?: Consumo; puede: boolean }) {
  const [d, setD] = useState(p.tope_diario_usd ?? "");
  const [m, setM] = useState(p.tope_mensual_usd ?? "");
  const valido = [d, m].every((v) => v === "" || (!isNaN(+v) && +v >= 0));
  const guardar = useAccion(() => unwrap(apiClient.PATCH("/api/ia/proveedores/{id}/", {
    params: { path: { id: p.id } },
    body: { tope_diario_usd: d === "" ? null : (+d).toFixed(2), tope_mensual_usd: m === "" ? null : (+m).toFixed(2) },
  })), { ok: "Topes actualizados.", error: "No se pudieron guardar los topes.", invalidar: ["proveedores", "consumo"] });

  return (
    <Box sx={{ p: 2, border: 1, borderColor: "divider", borderRadius: 2 }}>
      <Typography sx={{ fontWeight: 700, mb: 1 }}>{p.nombre}</Typography>
      {c?.bloqueado && <Alert severity="error" sx={{ mb: 1 }}>Tope alcanzado: este proveedor está bloqueado hasta el próximo periodo.</Alert>}
      {c && !c.bloqueado && c.alerta_80 && <Alert severity="warning" sx={{ mb: 1 }}>Consumo por encima del 80 % del tope.</Alert>}
      {c && <Stack direction={{ xs: "column", md: "row" }} spacing={2} sx={{ mb: 2 }}><Barra titulo="Hoy" c={c.diario} /><Barra titulo="Este mes" c={c.mensual} /></Stack>}
      {puede && (
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
          <TextField size="small" type="number" label="Tope diario (USD)" value={d} onChange={(e) => setD(e.target.value)} helperText="Vacío = sin tope" error={!valido} />
          <TextField size="small" type="number" label="Tope mensual (USD)" value={m} onChange={(e) => setM(e.target.value)} helperText="Vacío = sin tope" error={!valido} />
          <Box><Button variant="outlined" disabled={!valido || guardar.isPending} onClick={() => guardar.mutate()}>Guardar topes</Button></Box>
        </Stack>
      )}
    </Box>
  );
}

export function TopesTab() {
  const { data: provs, isLoading } = useProveedores();
  const { data: consumoData, isLoading: lc } = useConsumo();
  const consumo = consumoData?.proveedores;
  const { data: uso, isLoading: lu } = useUso();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.ia.proveedor.gestionar);
  if (isLoading) return <Skeleton variant="rounded" height={200} />;
  return (
    <Stack spacing={3}>
      <Stack spacing={1.5}>
        {!provs?.length && <Typography color="text.secondary">Configura un proveedor para definir topes.</Typography>}
        {provs?.map((p) => <Fila key={`${p.id}-${p.actualizado_en}`} p={p} c={consumo?.find((x) => x.proveedor_id === p.id)} puede={puede} />)}
      </Stack>
      <Box>
        <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 1 }}>Consumo del mes por función</Typography>
        {lc ? <Skeleton variant="rounded" height={90} /> : (
          <Table size="small">
            <TableHead><TableRow><TableCell>Función</TableCell><TableCell align="right">Llamadas</TableCell><TableCell align="right">Errores</TableCell><TableCell align="right">Tokens</TableCell><TableCell align="right">USD</TableCell></TableRow></TableHead>
            <TableBody>
              {consumoData?.por_funcion.map((f) => (
                <TableRow key={f.funcion}><TableCell>{f.funcion}</TableCell><TableCell align="right">{f.llamadas}</TableCell><TableCell align="right">{f.errores}</TableCell><TableCell align="right">{f.tokens}</TableCell><TableCell align="right">{f.costo_usd}</TableCell></TableRow>
              ))}
              {!consumoData?.por_funcion.length && <TableRow><TableCell colSpan={5}>Sin consumo este mes.</TableCell></TableRow>}
            </TableBody>
          </Table>
        )}
      </Box>
      <Box>
        <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 1 }}>Uso reciente</Typography>
        {lu ? <Skeleton variant="rounded" height={120} /> : (
          <Box sx={{ overflowX: "auto" }}>
            <Table size="small">
              <TableHead><TableRow><TableCell>Fecha</TableCell><TableCell>Función</TableCell><TableCell>Proveedor / modelo</TableCell><TableCell align="right">Tokens</TableCell><TableCell align="right">USD</TableCell><TableCell>Estado</TableCell></TableRow></TableHead>
              <TableBody>
                {uso?.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell>{formatDateTime(u.creado_en)}</TableCell><TableCell>{u.funcion}</TableCell>
                    <TableCell>{u.proveedor_nombre || "—"} · {u.modelo}{u.es_mock ? " (mock)" : ""}</TableCell>
                    <TableCell align="right">{(u.tokens_entrada ?? 0) + (u.tokens_salida ?? 0)}</TableCell><TableCell align="right">{u.costo_usd}</TableCell>
                    <TableCell>{u.exito ? "OK" : u.error || "Error"}</TableCell>
                  </TableRow>
                ))}
                {!uso?.length && <TableRow><TableCell colSpan={6}>Sin registros de uso.</TableCell></TableRow>}
              </TableBody>
            </Table>
          </Box>
        )}
      </Box>
    </Stack>
  );
}
