"use client";

import { useCallback, useMemo, useState } from "react";
import {
  addEdge, Background, Controls, MiniMap, ReactFlow, useEdgesState, useNodesState,
  type Connection, type Edge, type OnEdgesChange, type OnNodesChange,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider, List, ListItem, MenuItem,
  Paper, Tab, Tabs, TextField, Typography, useTheme,
} from "@mui/material";
import { CheckCircle2, Copy, Plus, Rocket, Save } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import { formatDateTime } from "@/utils/format";
import { notifyError } from "@/utils/notify";
import { Stack } from "./Stack";
import { NodoForm } from "./NodoForm";
import { SimuladorPanel } from "./SimuladorPanel";
import { COLORES, crearNodoTipos } from "./nodos";
import {
  unwrap, useAccion, type Catalogo, type FNode, type Flujo, type Grafo, type NodoData, type Validacion, type Version, type VersionResumen,
} from "./api";

const notaSchema = z.object({ nota: z.string().max(300, "Máximo 300 caracteres.") });

function aGrafo(g: unknown): Grafo {
  const o = (g ?? {}) as Partial<Grafo>;
  return { nodes: Array.isArray(o.nodes) ? o.nodes : [], edges: Array.isArray(o.edges) ? o.edges : [] };
}

// Solo lo que el backend necesita; sin estado de selección ni medidas de la librería.
const limpiar = (nodes: FNode[], edges: Edge[]) => ({
  nodes: nodes.map(({ id, type, position, data }) => ({ id, type, position, data })),
  edges: edges.map(({ id, source, target, sourceHandle, label }) => ({ id, source, target, ...(sourceHandle ? { sourceHandle } : {}), ...(label ? { label } : {}) })),
});

export function Lienzo({ flujo, catalogo, versiones, version, onVersion }: {
  flujo: Flujo; catalogo: Catalogo; versiones: VersionResumen[]; version: Version; onVersion: (n: number) => void;
}) {
  const tema = useTheme();
  const puede = useAuthStore((s) => s.hasPermission)(PERMISOS.flujos.flujo.gestionar);
  const inicial = useMemo(() => aGrafo(version.grafo), [version.grafo]);
  const [nodes, setNodes, onNodesChange] = useNodesState<FNode>(inicial.nodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(inicial.edges);
  const [sucio, setSucio] = useState(false);
  const [sel, setSel] = useState<string | null>(null);
  const [panel, setPanel] = useState(0);
  const [guardando, setGuardando] = useState(false);
  const [validacion, setValidacion] = useState<Validacion | null>(null);
  const nodeTypes = useMemo(() => crearNodoTipos(catalogo.nodos), [catalogo.nodos]);
  const nodo = nodes.find((n) => n.id === sel);
  const ultima = Math.max(0, ...versiones.map((v) => v.numero ?? 0));

  const alCambiarNodos = useCallback<OnNodesChange<FNode>>((c) => {
    onNodesChange(c);
    if (c.toArray().some((x) => x.type === "remove" || x.type === "add" || (x.type === "position" && !x.dragging))) setSucio(true);
  }, [onNodesChange]);
  const alCambiarAristas = useCallback<OnEdgesChange<Edge>>((c) => {
    onEdgesChange(c);
    if (c.toArray().some((x) => x.type === "remove")) setSucio(true);
  }, [onEdgesChange]);

  const conectar = (c: Connection) => {
    setEdges((es) => addEdge({ ...c, id: `e_${c.source}_${c.sourceHandle ?? "out"}_${c.target}`, label: c.sourceHandle ?? undefined }, es));
    setSucio(true);
  };
  // Cada salida admite una sola conexión: el motor toma la primera arista que encuentra.
  const valida = (c: Edge | Connection) => c.source !== c.target && !edges.some((e) => e.source === c.source && (e.sourceHandle ?? null) === (c.sourceHandle ?? null));

  const agregar = (tipo: string) => {
    const def = catalogo.nodos.find((n) => n.tipo === tipo);
    if (!def) return;
    const data: NodoData = {};
    if (tipo === "trigger") data.tipo = catalogo.triggers[0];
    if (tipo === "condicion") data.operador = catalogo.operadores[0];
    if (tipo === "captura") data.validacion = catalogo.validaciones_captura[0];
    if (tipo === "menu") data.opciones = [{ id: "1", titulo: "" }];
    const id = `${tipo}_${crypto.randomUUID().slice(0, 8)}`;
    const n = nodes.length;
    setNodes((ns) => [...ns, { id, type: tipo, data, position: { x: 80 + (n % 4) * 40, y: 60 + n * 70 } }]);
    setSel(id);
    setPanel(0);
    setSucio(true);
  };

  const cambiarData = (data: NodoData) => {
    setNodes((ns) => ns.map((n) => (n.id === sel ? { ...n, data } : n)));
    setSucio(true);
  };
  const eliminarNodo = () => {
    setNodes((ns) => ns.filter((n) => n.id !== sel));
    setEdges((es) => es.filter((e) => e.source !== sel && e.target !== sel));
    setSel(null);
    setSucio(true);
  };

  const { register, handleSubmit, reset, formState: { errors } } = useForm<z.infer<typeof notaSchema>>({ resolver: zodResolver(notaSchema), defaultValues: { nota: "" } });
  const [dlgNota, setDlgNota] = useState(false);

  const invalidar = ["versiones", "flujo", "lista", "version"];
  const nueva = useAccion((nota: string) => unwrap(apiClient.POST("/api/flujos/flujos/{id}/versiones/", {
    params: { path: { id: flujo.id } }, body: { grafo: limpiar(nodes, edges), nota },
  })), { ok: "Versión guardada como borrador.", error: "No se pudo guardar la versión.", invalidar });
  const publicar = useAccion(() => unwrap(apiClient.POST("/api/flujos/flujos/{id}/versiones/{numero}/publicar/", {
    params: { path: { id: flujo.id, numero: String(version.numero) } },
  })), { ok: `Versión ${version.numero} publicada.`, error: "No se pudo publicar la versión.", invalidar });
  const restaurar = useAccion(() => unwrap(apiClient.POST("/api/flujos/flujos/{id}/restaurar/", {
    params: { path: { id: flujo.id } }, body: { numero: version.numero },
  })), { ok: "Se creó un borrador a partir de esta versión.", error: "No se pudo restaurar la versión.", invalidar });

  const guardar = handleSubmit((v) => nueva.mutate(v.nota, {
    onSuccess: (r) => { setSucio(false); setDlgNota(false); reset(); onVersion((r as Version).numero); },
  }));

  const validar = async () => {
    setGuardando(true);
    try {
      setValidacion(await unwrap(apiClient.GET("/api/flujos/flujos/{id}/versiones/{numero}/validar/", { params: { path: { id: flujo.id, numero: String(version.numero) } } })) as unknown as Validacion);
    } catch (e) {
      notifyError(e, "No se pudo validar la versión.");
    } finally {
      setGuardando(false);
    }
  };

  const grafoActual = useCallback((): Grafo => limpiar(nodes, edges) as unknown as Grafo, [nodes, edges]);

  return (
    <Stack spacing={1.5}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
        <TextField select size="small" label="Versión" value={version.numero} onChange={(e) => onVersion(Number(e.target.value))} sx={{ minWidth: 280 }}
          helperText={sucio ? "Cambios sin guardar en el lienzo" : " "}>
          {versiones.map((v) => (
            <MenuItem key={v.id} value={v.numero}>v{v.numero} · {v.estado}{v.nota ? ` · ${v.nota}` : ""} · {formatDateTime(v.creado_en)}</MenuItem>
          ))}
        </TextField>
        <Chip size="small" color={version.estado === "publicada" ? "success" : "default"} label={String(version.estado)} />
        {flujo.version_activa_numero ? <Chip size="small" variant="outlined" label={`Activa: v${flujo.version_activa_numero}`} /> : <Chip size="small" variant="outlined" label="Sin versión publicada" />}
        <Box sx={{ flex: 1 }} />
        <Button size="small" startIcon={<CheckCircle2 size={15} />} disabled={guardando || sucio} onClick={validar}>Validar</Button>
        {puede && (
          <>
            <Button size="small" startIcon={<Copy size={15} />} disabled={sucio || version.numero === ultima || restaurar.isPending} onClick={() => restaurar.mutate()}>Restaurar</Button>
            <Button size="small" variant="outlined" startIcon={<Save size={15} />} disabled={nueva.isPending} onClick={() => setDlgNota(true)}>Guardar versión</Button>
            <Button size="small" variant="contained" startIcon={<Rocket size={15} />} disabled={sucio || version.estado === "publicada" || publicar.isPending} onClick={() => publicar.mutate()}>Publicar</Button>
          </>
        )}
      </Stack>
      {validacion && (
        <Alert severity={validacion.valido ? "success" : "error"} onClose={() => setValidacion(null)}>
          {validacion.valido ? `La versión ${version.numero} es válida y se puede publicar.` : (
            <List dense disablePadding>{validacion.errores.map((e, i) => <ListItem key={i} disableGutters sx={{ py: 0 }}>{e}</ListItem>)}</List>
          )}
        </Alert>
      )}
      {puede && sucio && <Alert severity="info">Hay cambios sin guardar: guarda una versión antes de validar o publicar. Cada guardado crea una versión nueva; el historial no se sobrescribe.</Alert>}

      <Stack direction={{ xs: "column", lg: "row" }} spacing={1.5}>
        <Paper variant="outlined" sx={{ flex: 1, height: { xs: 460, lg: "calc(100vh - 330px)" }, minHeight: 460 }}>
          <ReactFlow<FNode, Edge>
            nodes={nodes} edges={edges} nodeTypes={nodeTypes} className={tema.palette.mode}
            onNodesChange={alCambiarNodos} onEdgesChange={alCambiarAristas} onConnect={conectar} isValidConnection={valida}
            onNodeClick={(_, n) => { setSel(n.id); setPanel(0); }} onPaneClick={() => setSel(null)}
            nodesDraggable={puede} nodesConnectable={puede} elementsSelectable deleteKeyCode={puede ? ["Backspace", "Delete"] : null}
            fitView
          >
            <Background /><Controls showInteractive={false} />
            <MiniMap pannable zoomable nodeColor={(n) => COLORES[n.type ?? ""] ?? "#999"} />
          </ReactFlow>
        </Paper>
        <Paper variant="outlined" sx={{ width: { xs: "100%", lg: 340 }, flexShrink: 0, p: 1.5, maxHeight: { lg: "calc(100vh - 330px)" }, overflowY: "auto" }}>
          {puede && (
            <>
              <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>Agregar nodo</Typography>
              <Stack direction="row" flexWrap="wrap" sx={{ gap: 0.75 }}>
                {catalogo.nodos.map((n) => (
                  <Button key={n.tipo} size="small" variant="outlined" startIcon={<Plus size={13} />} onClick={() => agregar(n.tipo)}
                    disabled={n.tipo === "trigger" && nodes.some((x) => x.type === "trigger")} sx={{ borderColor: COLORES[n.tipo], color: COLORES[n.tipo] }}>
                    {n.nombre}
                  </Button>
                ))}
              </Stack>
              <Divider sx={{ my: 1.5 }} />
            </>
          )}
          <Tabs value={panel} onChange={(_, v) => setPanel(v)} sx={{ mb: 1.5 }}>
            <Tab label="Nodo" /><Tab label="Simulador" />
          </Tabs>
          {panel === 0 && (nodo
            ? <NodoForm key={nodo.id} nodo={nodo} catalogo={catalogo} onChange={cambiarData} onDelete={eliminarNodo} editable={puede} />
            : <Typography variant="body2" color="text.secondary">Selecciona un nodo del lienzo para editarlo. Arrastra desde el punto inferior de un nodo hasta otro para conectarlos.</Typography>)}
          {panel === 1 && <SimuladorPanel flujoId={flujo.id} grafo={grafoActual} />}
        </Paper>
      </Stack>

      <Dialog open={dlgNota} onClose={() => setDlgNota(false)} fullWidth maxWidth="xs">
        <form onSubmit={guardar}>
          <DialogTitle>Guardar nueva versión</DialogTitle>
          <DialogContent>
            <TextField autoFocus fullWidth sx={{ mt: 1 }} label="Nota (opcional)" {...register("nota")} error={!!errors.nota} helperText={errors.nota?.message ?? "Describe qué cambió."} />
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setDlgNota(false)}>Cancelar</Button>
            <Button type="submit" variant="contained" disabled={nueva.isPending}>Guardar</Button>
          </DialogActions>
        </form>
      </Dialog>
    </Stack>
  );
}
