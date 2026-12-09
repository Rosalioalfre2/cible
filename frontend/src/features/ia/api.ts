import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api";
import type { components } from "@/types/crm.api";
import { notifyError, notifySuccess } from "@/utils/notify";

export type Proveedor = components["schemas"]["AIProviderConfig"];
export type ProveedorInput = components["schemas"]["AIProviderConfigRequest"];
export type Ruta = components["schemas"]["AITaskRoute"];
export type RutaInput = components["schemas"]["AITaskRouteRequest"];
export type Prompt = components["schemas"]["AIPrompt"];
export type PromptInput = components["schemas"]["AIPromptRequest"];
export type Documento = components["schemas"]["KnowledgeDocument"];
export type UsoLog = components["schemas"]["AIUsageLog"];
export type SimuladorSalida = components["schemas"]["SimuladorSalida"];
export type SimuladorEntrada = components["schemas"]["SimuladorEntradaRequest"];

export interface Consumo {
  proveedor_id: number;
  proveedor: string;
  alerta_80: boolean;
  bloqueado: boolean;
  diario: { gasto_usd: string; tope_usd: string | null; porcentaje: number | null };
  mensual: { gasto_usd: string; tope_usd: string | null; porcentaje: number | null };
}
export interface ConsumoFuncion {
  funcion: string;
  llamadas: number;
  errores: number;
  tokens: number;
  costo_usd: string;
}
export interface Funciones {
  funciones: { clave: string; nombre: string }[];
  tipos_proveedor: { clave: string; nombre: string }[];
}

/** Lanza el cuerpo de error de la API (lo entiende utils/apiError). */
export async function unwrap<T>(p: Promise<{ data?: T; error?: unknown }>): Promise<T> {
  const { data, error } = await p;
  if (error) throw error;
  return data as T;
}

/** Algunas acciones devuelven lista simple y otras paginada. */
export function filas<T>(x: { results: T[] } | T[] | undefined): T[] {
  return !x ? [] : Array.isArray(x) ? x : x.results;
}

const PS = { page_size: 200 };
export const K = ["ia"] as const;

export const useFunciones = () =>
  useQuery({
    queryKey: [...K, "funciones"],
    queryFn: async () => (await unwrap(apiClient.GET("/api/ia/funciones/"))) as unknown as Funciones,
  });

export const useProveedores = () =>
  useQuery({
    queryKey: [...K, "proveedores"],
    queryFn: async () => (await unwrap(apiClient.GET("/api/ia/proveedores/", { params: { query: PS } }))).results,
  });

export const useRutas = () =>
  useQuery({
    queryKey: [...K, "rutas"],
    queryFn: async () => (await unwrap(apiClient.GET("/api/ia/rutas/", { params: { query: PS } }))).results,
  });

export const usePrompts = () =>
  useQuery({
    queryKey: [...K, "prompts"],
    queryFn: async () => (await unwrap(apiClient.GET("/api/ia/prompts/", { params: { query: PS } }))).results,
  });

export const useDocumentos = () =>
  useQuery({
    queryKey: [...K, "conocimiento"],
    queryFn: async () => (await unwrap(apiClient.GET("/api/ia/conocimiento/", { params: { query: PS } }))).results,
  });

export const useConsumo = () =>
  useQuery({
    queryKey: [...K, "consumo"],
    queryFn: async () => {
      return (await unwrap(apiClient.GET("/api/ia/consumo/"))) as unknown as {
        proveedores: Consumo[];
        por_funcion: ConsumoFuncion[];
      };
    },
  });

export const useUso = () =>
  useQuery({
    queryKey: [...K, "uso"],
    queryFn: async () => (await unwrap(apiClient.GET("/api/ia/uso/", { params: { query: { page_size: 15 } } }))).results,
  });

/** Mutación con invalidación, aviso de éxito y errores por notify. */
export function useAccion<V, R = unknown>(
  fn: (v: V) => Promise<R>,
  opts: { ok?: string; error: string; invalidar?: string[] },
) {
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

export const modelosDe = (p?: Proveedor): string[] => (Array.isArray(p?.modelos) ? (p.modelos as string[]) : []);
