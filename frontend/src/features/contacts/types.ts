import type { components } from "@/types/crm.api";

export type Contact = components["schemas"]["Contact"];
export type ContactRequest = components["schemas"]["ContactRequest"];
export type PatchedContactRequest = components["schemas"]["PatchedContactRequest"];
export type Contact360 = components["schemas"]["Contact360"];
export type ContactTag = components["schemas"]["ContactTag"];
export type ContactTagRequest = components["schemas"]["ContactTagRequest"];
export type AlliedOrganization = components["schemas"]["AlliedOrganization"];
export type AlliedOrganizationRequest = components["schemas"]["AlliedOrganizationRequest"];
export type CustomFieldDefinition = components["schemas"]["CustomFieldDefinition"];
export type CustomFieldDefinitionRequest = components["schemas"]["CustomFieldDefinitionRequest"];
export type HabeasDataRecord = components["schemas"]["HabeasDataRecord"];
export type HabeasDataUpdateRequest = components["schemas"]["HabeasDataUpdateRequest"];
export type HabeasDataEstado = components["schemas"]["HabeasDataConsentEstadoEnum"];
export type HabeasDataRequest = components["schemas"]["HabeasDataRequest"];
export type HabeasDataRequestCreate = components["schemas"]["HabeasDataRequestRequest"];
export type HabeasDataRequestDecision = components["schemas"]["HabeasDataRequestDecisionRequest"];
export type HabeasDataRequestReject = components["schemas"]["HabeasDataRequestRejectRequest"];
export type HabeasDataRequestExecute = components["schemas"]["HabeasDataRequestExecuteRequest"];
export type HabeasDataRequestSummary = components["schemas"]["HabeasDataRequestSummary"];
export type HabeasDataRequestTipo = components["schemas"]["HabeasDataRequestTipoEnum"];
export type HabeasDataRequestEstado = components["schemas"]["HabeasDataRequestEstadoEnum"];
export type PaginatedHabeasDataRequestList = components["schemas"]["PaginatedHabeasDataRequestList"];
export type CustomFieldTipo = components["schemas"]["CustomFieldDefinitionTipoEnum"];
export type CustomFieldEntidad = components["schemas"]["EntidadEnum"];
export type ContactImportResult = components["schemas"]["ContactImportResult"];
export type PaginatedContactList = components["schemas"]["PaginatedContactList"];
export type PaginatedAlliedOrganizationList = components["schemas"]["PaginatedAlliedOrganizationList"];
export type PaginatedContactTagList = components["schemas"]["PaginatedContactTagList"];
export type PaginatedCustomFieldDefinitionList = components["schemas"]["PaginatedCustomFieldDefinitionList"];
export type UserOption = components["schemas"]["User"];

export interface Contact360CaseItem {
  id: number;
  codigo: string;
  titulo: string;
  tablero: string;
  etapa: string;
  etapa_color?: string;
  prioridad: string;
  departamento?: string | null;
  asignado_a?: string | null;
  cerrado_en?: string | null;
  actualizado_en?: string | null;
}

export interface Contact360ActivityItem {
  id: number;
  caso_id: number;
  caso_codigo: string;
  tipo: string;
  resumen: string;
  fecha_vencimiento: string;
  hora_vencimiento?: string | null;
  semaforo: string;
  asignado_a?: string | null;
}

export interface Contact360HistoryItem {
  history_id: number;
  history_date: string;
  history_type: string;
  usuario?: string | null;
  nombre_completo?: string;
  habeas_data_estado?: string;
  razon?: string;
}

export interface Contact360Metrics {
  total_casos?: number;
  casos_abiertos?: number;
  actividades_vencidas?: number;
  actividades_hoy?: number;
  actividades_futuras?: number;
}

export interface ContactFilters {
  page?: number;
  page_size?: number;
  search?: string;
  etiqueta?: string;
  habeas_data_estado?: string;
  organizacion_aliada?: string;
  propietario?: string;
  incluir_archivados?: boolean;
  activo?: "true" | "false" | "";
}

export interface AlliedOrgFilters {
  page?: number;
  page_size?: number;
  search?: string;
  tipo?: string;
  activo?: "true" | "false" | "";
}

export interface HabeasDataRequestFilters {
  page?: number;
  page_size?: number;
  search?: string;
  tipo?: string;
  estado?: string;
  contacto?: number;
  vencidas?: boolean;
}

export function unwrapArray<T>(data: T[] | { results?: T[] } | null | undefined): T[] {
  if (!data) return [];
  if (Array.isArray(data)) return data;
  return Array.isArray(data.results) ? data.results : [];
}

export type DuplicateGroup = components["schemas"]["DuplicateGroup"];
export type ContactTimelineEvent = components["schemas"]["ContactTimelineEvent"];
