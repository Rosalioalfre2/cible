import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, apiRequestFormData } from "@/lib/api";
import type { components } from "@/types/crm.api";
import { notifyError, notifySuccess } from "@/utils/notify";

export type Comentario = components["schemas"]["Comment"];
export type Regla = components["schemas"]["CommentRule"];
export type ReglaInput = components["schemas"]["CommentRuleRequest"];
export type Publicacion = components["schemas"]["ScheduledPost"];
export type Canal = components["schemas"]["Channel"];
export type AccionComentario = "ocultar" | "mostrar" | "eliminar";

async function unwrap<T>(p: Promise<{ data?: unknown; error?: unknown }>): Promise<T> {
  const { data, error } = await p;
  if (error) throw error;
  return data as T;
}

const PS = { page_size: 200 };
const K = ["social"] as const;

export const useCanalesSociales = () =>
  useQuery({
    queryKey: ["canales", "todos"],
    queryFn: async () => (await unwrap<{ results: Canal[] }>(apiClient.GET("/api/channels/canales/", { params: { query: PS } }))).results,
    select: (cs) => cs.filter((c) => c.tipo === "instagram" || c.tipo === "messenger"),
  });

export interface FiltroComentarios { canal: string; estado: string; respondido: string; search: string }

export const useComentarios = (f: FiltroComentarios) =>
  useQuery({
    queryKey: [...K, "comentarios", f],
    queryFn: async () => {
      const query = { page_size: 100, ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)) };
      return (await unwrap<{ results: Comentario[] }>(apiClient.GET("/api/social/comentarios/", { params: { query: query as never } }))).results;
    },
  });

export const useReglas = (habilitado: boolean) =>
  useQuery({
    queryKey: [...K, "reglas"], enabled: habilitado,
    queryFn: async () => (await unwrap<{ results: Regla[] }>(apiClient.GET("/api/social/reglas/", { params: { query: PS } }))).results,
  });

export const usePublicaciones = (desde: string, hasta: string) =>
  useQuery({
    queryKey: [...K, "publicaciones", desde, hasta],
    queryFn: async () => (await unwrap<{ results: Publicacion[] }>(
      apiClient.GET("/api/social/publicaciones/", { params: { query: { ...PS, desde, hasta } as never } }))).results,
  });

function useAccion<V, R>(fn: (v: V) => Promise<R>, ok: string, key: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => { notifySuccess(ok); qc.invalidateQueries({ queryKey: [...K, key] }); },
    onError: (e) => notifyError(e),
  });
}

export const useModerar = () =>
  useAccion(({ id, accion }: { id: number; accion: AccionComentario }) =>
    unwrap<Comentario>(apiClient.POST(`/api/social/comentarios/{id}/${accion}/`, { params: { path: { id } }, body: {} as never })),
    "Comentario actualizado.", "comentarios");

export const useResponder = () =>
  useAccion(({ id, texto }: { id: number; texto: string }) =>
    unwrap<Comentario>(apiClient.POST("/api/social/comentarios/{id}/responder/", { params: { path: { id } }, body: { texto } })),
    "Respuesta enviada.", "comentarios");

export const useGuardarRegla = () =>
  useAccion(({ id, body }: { id?: number; body: ReglaInput }) =>
    id
      ? unwrap<Regla>(apiClient.PUT("/api/social/reglas/{id}/", { params: { path: { id } }, body }))
      : unwrap<Regla>(apiClient.POST("/api/social/reglas/", { body })),
    "Regla guardada.", "reglas");

export const useEliminarRegla = () =>
  useAccion((id: number) => unwrap<unknown>(apiClient.DELETE("/api/social/reglas/{id}/", { params: { path: { id } } })), "Regla eliminada.", "reglas");

export const useGuardarPublicacion = () =>
  useAccion(({ id, datos }: { id?: number; datos: FormData }) =>
    apiRequestFormData<Publicacion>(id ? `/api/social/publicaciones/${id}/` : "/api/social/publicaciones/", id ? "PATCH" : "POST", datos),
    "Publicación guardada.", "publicaciones");

export type AccionPublicacion = "cancelar" | "publicar-ahora";
export const useAccionPublicacion = () =>
  useAccion(({ id, accion }: { id: number; accion: AccionPublicacion }) =>
    unwrap<Publicacion>(apiClient.POST(`/api/social/publicaciones/{id}/${accion}/`, { params: { path: { id } }, body: {} as never })),
    "Publicación actualizada.", "publicaciones");

export const useEliminarPublicacion = () =>
  useAccion((id: number) => unwrap<unknown>(apiClient.DELETE("/api/social/publicaciones/{id}/", { params: { path: { id } } })), "Publicación eliminada.", "publicaciones");
