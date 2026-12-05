import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Edge, Node } from "@xyflow/react";
import { apiClient } from "@/lib/api";
import type { components } from "@/types/crm.api";
import { filas, unwrap } from "@/features/ia/api";
import { notifyError, notifySuccess } from "@/utils/notify";

export { filas, unwrap };

export type Flujo = components["schemas"]["Flow"];
export type VersionResumen = components["schemas"]["FlowVersionResumen"];
export type Version = components["schemas"]["FlowVersion"];
export type Ejecucion = components["schemas"]["FlowRun"];

export type NodoData = Record<string, unknown>;
export type FNode = Node<NodoData>;
export type Grafo = { nodes: FNode[]; edges: Edge[] };

export interface Catalogo {
  nodos: { tipo: string; nombre: string; handles: string[]; requeridos: string[] }[];
  triggers: string[];
  operadores: string[];
  validaciones_captura: string[];
}
export interface Validacion {
  valido: boolean;
  errores: string[];
}
export interface Simulacion {
  estado: string;
  error: string;
  pasos: { entrada: string | null; eventos: Record<string, unknown>[]; estado: string; nodo_actual: string }[];
  variables: Record<string, unknown>;
  recorrido: string[];
}

const K = ["flujos"] as const;

export const useCatalogo = () =>
  useQuery({
    queryKey: [...K, "catalogo"],
    staleTime: Infinity,
    queryFn: async () => (await unwrap(apiClient.GET("/api/flujos/catalogo/"))) as unknown as Catalogo,
  });

export const useFlujos = () =>
  useQuery({
    queryKey: [...K, "lista"],
    queryFn: async () => (await unwrap(apiClient.GET("/api/flujos/flujos/", { params: { query: { page_size: 200 } } }))).results,
  });

export const useFlujo = (id: number) =>
  useQuery({
    queryKey: [...K, "flujo", id],
    queryFn: () => unwrap(apiClient.GET("/api/flujos/flujos/{id}/", { params: { path: { id } } })),
  });

export const useVersiones = (id: number) =>
  useQuery({
    queryKey: [...K, "versiones", id],
    queryFn: async () =>
      filas(await unwrap(apiClient.GET("/api/flujos/flujos/{id}/versiones/", { params: { path: { id } } }))) as VersionResumen[],
  });

export const useVersion = (id: number, numero?: number) =>
  useQuery({
    queryKey: [...K, "version", id, numero],
    enabled: numero !== undefined,
    queryFn: () => unwrap(apiClient.GET("/api/flujos/flujos/{id}/versiones/{numero}/", { params: { path: { id, numero: String(numero) } } })),
  });

export const useEjecuciones = () =>
  useQuery({
    queryKey: [...K, "ejecuciones"],
    queryFn: async () => (await unwrap(apiClient.GET("/api/flujos/ejecuciones/", { params: { query: { page_size: 30 } } }))).results,
  });

export const useAreas = () =>
  useQuery({
    queryKey: ["core", "departamentos"],
    queryFn: async () => (await unwrap(apiClient.GET("/api/core/departamentos/"))).results,
  });

/** Mutación con aviso de éxito, errores por notify e invalidación de ["flujos", ...]. */
export function useAccion<V, R = unknown>(fn: (v: V) => Promise<R>, opts: { ok?: string; error: string; invalidar?: string[] }) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      if (opts.ok) notifySuccess(opts.ok);
      (opts.invalidar ?? []).forEach((k) => qc.invalidateQueries({ queryKey: [...K, k] }));
    },
    onError: (e) => notifyError(e, opts.error),
  });
}
