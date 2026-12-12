import { apiClient } from "@/lib/api";
import { unwrapArray } from "@/features/contacts/types";
import type {
  ActivityFilters,
  ActivityType,
  ActivityTypeRequest,
  Board,
  BoardRequest,
  BoardStage,
  BoardStageRequest,
  CalendarEvent,
  Case,
  CaseActivity,
  CaseActivityRequest,
  CaseDerivation,
  CaseFilters,
  CaseNote,
  CaseNoteRequest,
  CaseRequest,
  ChatterCategory,
  ChatterItem,
  DepartmentOption,
  DeriveCaseRequest,
  IndicadorTablero,
  KanbanBoardResponse,
  MoveStageRequest,
  PaginatedCaseActivityList,
  PaginatedCaseList,
  PatchedCaseRequest,
  SemaphoreSummary,
} from "./types";

function cleanQuery(obj: Record<string, unknown>): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};
  for (const [k, v] of Object.entries(obj)) {
    if (v !== undefined && v !== null && v !== "") {
      out[k] = v as string | number | boolean;
    }
  }
  return out;
}

// Tableros y etapas
export async function listBoards(): Promise<Board[]> {
  const { data, error } = await apiClient.GET("/api/crm/tableros/", {
    params: { query: { page_size: 100 } },
  });
  if (error || !data) throw error;
  return data.results;
}

export async function createBoard(body: BoardRequest): Promise<Board> {
  const { data, error } = await apiClient.POST("/api/crm/tableros/", { body });
  if (error || !data) throw error;
  return data;
}

export async function updateBoard(id: number, body: Partial<BoardRequest>): Promise<Board> {
  const { data, error } = await apiClient.PATCH("/api/crm/tableros/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteBoard(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/crm/tableros/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

export async function getBoardKanban(
  boardId: number,
  filters: CaseFilters = {},
): Promise<KanbanBoardResponse> {
  const query = cleanQuery({
    search: filters.search?.trim(),
    etapa: filters.etapa,
    departamento: filters.departamento,
    asignado_a: filters.asignado_a,
    prioridad: filters.prioridad,
    etiqueta: filters.etiqueta,
    abierto: filters.abierto,
    semaforo: filters.semaforo,
  });
  const { data, error } = await apiClient.GET("/api/crm/tableros/{id}/kanban/", {
    params: {
      path: { id: boardId },
      query: query as unknown as undefined,
    },
  });
  if (error || !data) throw error;
  return data;
}

export async function reorderBoardStages(
  boardId: number,
  etapasIds: number[],
): Promise<BoardStage[]> {
  const { data, error } = await apiClient.POST("/api/crm/tableros/{id}/reordenar-etapas/", {
    params: { path: { id: boardId } },
    body: { etapas_ids: etapasIds } as unknown as BoardRequest,
  });
  if (error) throw error;
  return unwrapArray<BoardStage>(data as BoardStage[] | { results?: BoardStage[] });
}

export async function createBoardStage(body: BoardStageRequest): Promise<BoardStage> {
  const { data, error } = await apiClient.POST("/api/crm/etapas/", { body });
  if (error || !data) throw error;
  return data;
}

export async function updateBoardStage(
  id: number,
  body: Partial<BoardStageRequest>,
): Promise<BoardStage> {
  const { data, error } = await apiClient.PATCH("/api/crm/etapas/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteBoardStage(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/crm/etapas/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

// Tipos de actividad
export async function listActivityTypes(): Promise<ActivityType[]> {
  const { data, error } = await apiClient.GET("/api/crm/tipos-actividad/", {
    params: { query: { page_size: 100 } },
  });
  if (error || !data) throw error;
  return data.results;
}

export async function createActivityType(body: ActivityTypeRequest): Promise<ActivityType> {
  const { data, error } = await apiClient.POST("/api/crm/tipos-actividad/", { body });
  if (error || !data) throw error;
  return data;
}

export async function updateActivityType(
  id: number,
  body: Partial<ActivityTypeRequest>,
): Promise<ActivityType> {
  const { data, error } = await apiClient.PATCH("/api/crm/tipos-actividad/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteActivityType(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/crm/tipos-actividad/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

// Casos
export async function listCases(filters: CaseFilters): Promise<PaginatedCaseList> {
  const query = cleanQuery({
    page: filters.page ?? 1,
    page_size: filters.page_size ?? 25,
    tablero: filters.tablero,
    etapa: filters.etapa,
    departamento: filters.departamento,
    asignado_a: filters.asignado_a,
    prioridad: filters.prioridad,
    etiqueta: filters.etiqueta,
    abierto: filters.abierto,
    semaforo: filters.semaforo,
    search: filters.search?.trim(),
    ordering: filters.ordering,
  });
  const { data, error } = await apiClient.GET("/api/crm/casos/", {
    params: { query: query as unknown as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function getCase(id: number): Promise<Case> {
  const { data, error } = await apiClient.GET("/api/crm/casos/{id}/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function createCase(body: CaseRequest): Promise<Case> {
  const { data, error } = await apiClient.POST("/api/crm/casos/", { body });
  if (error || !data) throw error;
  return data;
}

export async function updateCase(id: number, body: PatchedCaseRequest): Promise<Case> {
  const { data, error } = await apiClient.PATCH("/api/crm/casos/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteCase(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/crm/casos/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

export async function moveCaseStage(
  id: number,
  body: Omit<MoveStageRequest, "nota"> & { nota?: string },
): Promise<Case> {
  const { data, error } = await apiClient.POST("/api/crm/casos/{id}/mover-etapa/", {
    params: { path: { id } },
    body: { ...body, nota: body.nota ?? "" },
  });
  if (error || !data) throw error;
  return data;
}

export async function deriveCase(id: number, body: DeriveCaseRequest): Promise<CaseDerivation> {
  const { data, error } = await apiClient.POST("/api/crm/casos/{id}/derivar/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function listCaseDerivations(caseId: number): Promise<CaseDerivation[]> {
  const { data, error } = await apiClient.GET("/api/crm/casos/{id}/derivaciones/", {
    params: { path: { id: caseId } },
  });
  if (error) throw error;
  return unwrapArray<CaseDerivation>(data as CaseDerivation[] | { results?: CaseDerivation[] });
}

export async function getCaseChatter(
  caseId: number,
  categoria: ChatterCategory = "todo",
): Promise<ChatterItem[]> {
  const { data, error } = await apiClient.GET("/api/crm/casos/{id}/chatter/", {
    params: { path: { id: caseId }, query: { categoria } },
  });
  if (error) throw error;
  return unwrapArray<ChatterItem>(data as ChatterItem[] | { results?: ChatterItem[] });
}

export async function createCaseNote(
  caseId: number,
  body: Omit<CaseNoteRequest, "caso">,
): Promise<CaseNote> {
  const { data, error } = await apiClient.POST("/api/crm/casos/{id}/notas/", {
    params: { path: { id: caseId } },
    body: { ...body, caso: caseId },
  });
  if (error || !data) throw error;
  return data as unknown as CaseNote;
}

export async function listCaseActivities(caseId: number): Promise<CaseActivity[]> {
  const { data, error } = await apiClient.GET("/api/crm/casos/{id}/actividades/", {
    params: { path: { id: caseId } },
  });
  if (error) throw error;
  return unwrapArray<CaseActivity>(data as CaseActivity[] | { results?: CaseActivity[] });
}

export async function createCaseActivity(
  caseId: number,
  body: Omit<CaseActivityRequest, "caso">,
): Promise<CaseActivity> {
  const { data, error } = await apiClient.POST("/api/crm/casos/{id}/actividades/", {
    params: { path: { id: caseId } },
    body: { ...body, caso: caseId },
  });
  if (error || !data) throw error;
  return data as unknown as CaseActivity;
}

export async function listCalendarEvents(params: {
  desde?: string;
  hasta?: string;
  tablero?: number | "";
  departamento?: number | "";
  asignado_a?: string;
}): Promise<CalendarEvent[]> {
  const query = cleanQuery({
    desde: params.desde,
    hasta: params.hasta,
    tablero: params.tablero || undefined,
    departamento: params.departamento || undefined,
    asignado_a: params.asignado_a || undefined,
  });
  const { data, error } = await apiClient.GET("/api/crm/casos/calendario/", {
    params: {
      query: query as unknown as {
        asignado_a?: string;
        departamento?: number;
        desde?: string;
        hasta?: string;
        tablero?: number;
      },
    },
  });
  if (error) throw error;
  return unwrapArray<CalendarEvent>(data as CalendarEvent[] | { results?: CalendarEvent[] });
}

// Actividades globales & Semáforo
export async function listGlobalActivities(
  filters: ActivityFilters,
): Promise<PaginatedCaseActivityList> {
  const query = cleanQuery({
    page: filters.page ?? 1,
    page_size: filters.page_size ?? 25,
    tablero: filters.tablero,
    asignado_a: filters.asignado_a,
    estado: filters.estado,
    semaforo: filters.semaforo,
  });
  const { data, error } = await apiClient.GET("/api/crm/actividades/", {
    params: { query: query as unknown as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function getSemaphoreSummary(params: {
  tablero?: number | "";
  departamento?: number | "";
  asignado_a?: string;
}): Promise<SemaphoreSummary> {
  const query = cleanQuery({
    tablero: params.tablero,
    departamento: params.departamento,
    asignado_a: params.asignado_a,
  });
  const { data, error } = await apiClient.GET("/api/crm/actividades/resumen-semaforo/", {
    params: { query: query as unknown as undefined },
  });
  if (error || !data) throw error;
  return data;
}

export async function completeActivity(id: number, resultado: string): Promise<CaseActivity> {
  const { data, error } = await apiClient.POST("/api/crm/actividades/{id}/completar/", {
    params: { path: { id } },
    body: { resultado },
  });
  if (error || !data) throw error;
  return data;
}

export async function cancelActivity(id: number): Promise<CaseActivity> {
  const { data, error } = await apiClient.POST("/api/crm/actividades/{id}/cancelar/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

// Departamentos (catálogo core)
export async function listDepartments(): Promise<DepartmentOption[]> {
  const { data, error } = await apiClient.GET("/api/core/departamentos/", {
    params: { query: { page_size: 100 } },
  });
  if (error || !data) return [];
  return data.results.filter((d) => d.activo !== false);
}

// Indicadores por tablero y etapa (tablero de la Dirección)
export async function getIndicadores(): Promise<IndicadorTablero[]> {
  const { data, error } = await apiClient.GET("/api/crm/tableros/indicadores/");
  if (error || !data) throw error;
  return data;
}
