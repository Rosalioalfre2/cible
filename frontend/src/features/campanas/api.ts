import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { API_BASE_URL, apiClient, apiRequestFormData } from "@/lib/api";
import type { components } from "@/types/crm.api";
import { notifyError, notifySuccess } from "@/utils/notify";

export type Plantilla = components["schemas"]["Template"];
export type Campana = components["schemas"]["Campaign"];
export type CampanaInput = components["schemas"]["CampaignRequest"];
export type Secuencia = components["schemas"]["Sequence"];
export type SecuenciaInput = components["schemas"]["SequenceRequest"];
export type Canal = components["schemas"]["Channel"];
export type Etiqueta = components["schemas"]["ContactTag"];

export interface ResumenCampana {
  total: number; pendientes: number; enviados: number; fallidos: number; omitidos: number;
}
export interface ReporteSLA {
  total: number; incumplidas: number; cumplimiento_pct: number | null;
  por_departamento: { nombre_departamento: string | null; total: number; incumplidas: number }[];
}
export interface ReporteTiempos {
  respondidas: number; primera_respuesta_promedio_seg: number | null;
  por_asesor: { asesor: string | null; conversaciones: number; primera_respuesta_promedio_seg: number | null }[];
}
export interface ReporteCSAT { respuestas: number; promedio: number | null; distribucion: Record<string, number> }
export interface ErrorFila { fila?: number; error?: string; [k: string]: unknown }
export interface InformeImportacion {
  dry_run: boolean;
  contactos?: { creados: number; actualizados: number; omitidos: number; errores: ErrorFila[] };
  embudos?: { tableros_creados: number; etapas_creadas: number; etapas_actualizadas: number; errores: ErrorFila[] };
  reglas?: { creadas: number; actualizadas: number; errores: ErrorFila[] };
}

async function unwrap<T>(p: Promise<{ data?: unknown; error?: unknown }>): Promise<T> {
  const { data, error } = await p;
  if (error) throw error;
  return data as T;
}

const PS = { page_size: 200 };
const K = ["campanas"] as const;

export const usePlantillas = () =>
  useQuery({ queryKey: [...K, "plantillas"], queryFn: async () => (await unwrap<{ results: Plantilla[] }>(apiClient.GET("/api/campanas/plantillas/", { params: { query: PS } }))).results });

export const useCanales = () =>
  useQuery({ queryKey: ["canales", "todos"], queryFn: async () => (await unwrap<{ results: Canal[] }>(apiClient.GET("/api/channels/canales/", { params: { query: PS } }))).results });

export const useEtiquetas = () =>
  useQuery({ queryKey: ["etiquetas", "todas"], queryFn: async () => (await unwrap<{ results: Etiqueta[] }>(apiClient.GET("/api/contacts/etiquetas/", { params: { query: PS } }))).results });

export const useCampanas = () =>
  useQuery({
    queryKey: [...K, "campanas"],
    queryFn: async () => (await unwrap<{ results: Campana[] }>(apiClient.GET("/api/campanas/campanas/", { params: { query: PS } }))).results,
    // refresca el progreso de campañas en curso
    refetchInterval: (q) => (q.state.data?.some((c) => c.estado === "en_curso") ? 5000 : false),
  });

export const useSecuencias = () =>
  useQuery({ queryKey: [...K, "secuencias"], queryFn: async () => (await unwrap<{ results: Secuencia[] }>(apiClient.GET("/api/campanas/secuencias/", { params: { query: PS } }))).results });

function useAccion<V, R>(fn: (v: V) => Promise<R>, ok: string, key: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => { notifySuccess(ok); qc.invalidateQueries({ queryKey: [...K, key] }); },
    onError: (e) => notifyError(e),
  });
}

export const useSincronizar = () =>
  useAccion(
    (canal: number) => unwrap<{ creadas: number; actualizadas: number }>(apiClient.POST("/api/campanas/plantillas/sincronizar/", { body: { canal } as never })),
    "Plantillas sincronizadas.", "plantillas",
  );

export const useCrearCampana = () =>
  useAccion((body: CampanaInput) => unwrap<Campana>(apiClient.POST("/api/campanas/campanas/", { body })), "Campaña creada.", "campanas");

export type AccionCampana = "lanzar" | "programar" | "pausar" | "cancelar";
export const useAccionCampana = () =>
  useAccion(
    ({ id, accion }: { id: number; accion: AccionCampana }) =>
      unwrap<Campana>(apiClient.POST(`/api/campanas/campanas/{id}/${accion}/`, { params: { path: { id } }, body: {} as never })),
    "Campaña actualizada.", "campanas",
  );

export const useGuardarSecuencia = () =>
  useAccion(
    ({ id, body }: { id?: number; body: SecuenciaInput }) =>
      id
        ? unwrap<Secuencia>(apiClient.PUT("/api/campanas/secuencias/{id}/", { params: { path: { id } }, body }))
        : unwrap<Secuencia>(apiClient.POST("/api/campanas/secuencias/", { body })),
    "Secuencia guardada.", "secuencias",
  );

export const useEliminarSecuencia = () =>
  useAccion((id: number) => unwrap<unknown>(apiClient.DELETE("/api/campanas/secuencias/{id}/", { params: { path: { id } } })), "Secuencia eliminada.", "secuencias");

export function useReporte<T>(tipo: "sla" | "tiempos-respuesta" | "csat", desde: string, hasta: string) {
  return useQuery({
    queryKey: ["reportes", tipo, desde, hasta],
    queryFn: async () => {
      const query = { ...(desde && { desde }), ...(hasta && { hasta }) };
      const path = `/api/campanas/reportes/${tipo}/` as "/api/campanas/reportes/sla/";
      return unwrap<T>(apiClient.GET(path, { params: { query } as never }));
    },
  });
}

export function useImportarAumenta2() {
  return useMutation({
    mutationFn: ({ archivos, dryRun }: { archivos: Partial<Record<"contactos" | "embudos" | "reglas", File>>; dryRun: boolean }) => {
      const fd = new FormData();
      for (const [k, f] of Object.entries(archivos)) if (f) fd.append(k, f);
      fd.append("dry_run", String(dryRun));
      return apiRequestFormData<InformeImportacion>("/api/migracion/aumenta2/", "POST", fd);
    },
    onError: (e) => notifyError(e),
  });
}
