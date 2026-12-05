import { apiClient } from "@/lib/api";
import type { components } from "@/types/crm.api";

export type Organizacion = components["schemas"]["Organizacion"];
export type OrganizacionAltaRequest = components["schemas"]["OrganizacionAltaRequest"];
export type OrganizacionAltaRespuesta = components["schemas"]["OrganizacionAltaRespuesta"];
export type MetricasOrganizacion = components["schemas"]["MetricasOrganizacion"];
export type Dominio = components["schemas"]["Dominio"];
export type EntrarComoRespuesta = components["schemas"]["EntrarComoRespuesta"];

/** Entrada de `consumo_ia` (ai_engine.services.estado_consumo). El contrato la declara genérica. */
export interface ConsumoProveedor {
  proveedor_id: number;
  proveedor: string;
  alerta_80: boolean;
  bloqueado: boolean;
  diario: { gasto_usd: string; tope_usd: string | null; porcentaje: number | null };
  mensual: { gasto_usd: string; tope_usd: string | null; porcentaje: number | null };
}

export const PLATAFORMA_KEYS = {
  organizaciones: ["plataforma", "organizaciones"] as const,
  organizacion: (id: number) => ["plataforma", "organizaciones", id] as const,
  metricas: (id: number) => ["plataforma", "organizaciones", id, "metricas"] as const,
};

export async function listarOrganizaciones(page = 1) {
  const { data, error } = await apiClient.GET("/api/plataforma/organizaciones/", {
    params: { query: { page, page_size: 50 } },
  });
  if (error || !data) throw error;
  return data;
}

export async function obtenerOrganizacion(id: number): Promise<Organizacion> {
  const { data, error } = await apiClient.GET("/api/plataforma/organizaciones/{id}/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function obtenerMetricas(id: number): Promise<MetricasOrganizacion> {
  const { data, error } = await apiClient.GET("/api/plataforma/organizaciones/{id}/metricas/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function crearOrganizacion(body: OrganizacionAltaRequest): Promise<OrganizacionAltaRespuesta> {
  const { data, error } = await apiClient.POST("/api/plataforma/organizaciones/", { body });
  if (error || !data) throw error;
  return data;
}

export async function cambiarEstadoOrganizacion(id: number, accion: "suspender" | "reactivar"): Promise<Organizacion> {
  const path = { params: { path: { id } } };
  const { data, error } =
    accion === "suspender"
      ? await apiClient.POST("/api/plataforma/organizaciones/{id}/suspender/", path)
      : await apiClient.POST("/api/plataforma/organizaciones/{id}/reactivar/", path);
  if (error || !data) throw error;
  return data;
}

export async function crearDominio(orgId: number, dominio: string, esPrincipal: boolean): Promise<Dominio> {
  const { data, error } = await apiClient.POST("/api/plataforma/organizaciones/{id}/dominios/", {
    params: { path: { id: orgId } },
    body: { dominio, es_principal: esPrincipal },
  });
  if (error || !data) throw error;
  return data;
}

export async function marcarDominioPrincipal(orgId: number, dominioId: number): Promise<Dominio> {
  const { data, error } = await apiClient.PATCH(
    "/api/plataforma/organizaciones/{id}/dominios/{dominio_id}/",
    { params: { path: { id: orgId, dominio_id: String(dominioId) } }, body: { es_principal: true } },
  );
  if (error || !data) throw error;
  return data;
}

export async function eliminarDominio(orgId: number, dominioId: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/plataforma/organizaciones/{id}/dominios/{dominio_id}/", {
    params: { path: { id: orgId, dominio_id: String(dominioId) } },
  });
  if (error) throw error;
}

export async function entrarComoOrganizacion(orgId: number): Promise<EntrarComoRespuesta> {
  const { data, error } = await apiClient.POST("/api/plataforma/organizaciones/{id}/entrar-como/", {
    params: { path: { id: orgId } },
    body: {},
  });
  if (error || !data) throw error;
  return data;
}
