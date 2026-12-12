import type { components } from "@/types/crm.api";

export type Board = components["schemas"]["Board"];
export type BoardRequest = components["schemas"]["BoardRequest"];
export type BoardStage = components["schemas"]["BoardStage"];
export type BoardStageRequest = components["schemas"]["BoardStageRequest"];
export type ActivityType = components["schemas"]["ActivityType"];
export type ActivityTypeRequest = components["schemas"]["ActivityTypeRequest"];
export type Case = components["schemas"]["Case"];
export type CaseRequest = components["schemas"]["CaseRequest"];
export type PatchedCaseRequest = components["schemas"]["PatchedCaseRequest"];
export type CasePrioridad = components["schemas"]["CasePrioridadEnum"];
export type CaseActivity = components["schemas"]["CaseActivity"];
export type CaseActivityRequest = components["schemas"]["CaseActivityRequest"];
export type CaseActivityEstado = components["schemas"]["CaseActivityEstadoEnum"];
export type CaseNote = components["schemas"]["CaseNote"];
export type CaseNoteRequest = components["schemas"]["CaseNoteRequest"];
export type CaseNoteTipo = components["schemas"]["CaseNoteTipoEnum"];
export type CaseDerivation = components["schemas"]["CaseDerivation"];
export type DeriveCaseRequest = components["schemas"]["DeriveCaseRequest"];
export type MoveStageRequest = components["schemas"]["MoveStageRequest"];
export type ChatterItem = components["schemas"]["ChatterItem"];
export type KanbanBoardResponse = components["schemas"]["KanbanBoardResponse"];
export type KanbanColumn = components["schemas"]["KanbanColumn"];
export type CalendarEvent = components["schemas"]["CalendarEvent"];
export type SemaphoreSummary = components["schemas"]["SemaphoreSummary"];
export type IndicadorTablero = components["schemas"]["IndicadorTablero"];
export type IndicadorEtapa = components["schemas"]["IndicadorEtapa"];
export type PaginatedCaseList = components["schemas"]["PaginatedCaseList"];
export type PaginatedCaseActivityList = components["schemas"]["PaginatedCaseActivityList"];
export type DepartmentOption = components["schemas"]["Department"];

export interface ProximaActividadSnapshot {
  id: number;
  tipo_id?: number;
  tipo_nombre?: string;
  tipo_color?: string;
  resumen: string;
  fecha_vencimiento: string;
  hora_vencimiento?: string | null;
  semaforo: string;
  asignado_a_nombre?: string | null;
}

export interface CaseFilters {
  tablero?: number | "";
  etapa?: number | "";
  departamento?: number | "";
  asignado_a?: string;
  prioridad?: string;
  etiqueta?: string;
  abierto?: "" | "true" | "false";
  semaforo?: "" | "vencida" | "hoy" | "futura" | "sin_actividades";
  search?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
}

export interface ActivityFilters {
  tablero?: number | "";
  asignado_a?: string;
  estado?: "" | "pendiente" | "completada" | "cancelada";
  semaforo?: "" | "vencida" | "hoy" | "futura";
  page?: number;
  page_size?: number;
}

export type ChatterCategory = "todo" | "nota" | "cambio" | "derivacion" | "actividad";
