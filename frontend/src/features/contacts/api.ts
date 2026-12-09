import { API_BASE_URL, apiClient, apiRequestFormData } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import {
  type AlliedOrgFilters,
  type AlliedOrganization,
  type AlliedOrganizationRequest,
  type Contact,
  type Contact360,
  type ContactFilters,
  type ContactImportResult,
  type ContactRequest,
  type ContactTag,
  type ContactTimelineEvent,
  type DuplicateGroup,
  type ContactTagRequest,
  type CustomFieldDefinition,
  type CustomFieldDefinitionRequest,
  type CustomFieldEntidad,
  type HabeasDataRecord,
  type HabeasDataRequest,
  type HabeasDataRequestCreate,
  type HabeasDataRequestDecision,
  type HabeasDataRequestExecute,
  type HabeasDataRequestFilters,
  type HabeasDataRequestReject,
  type HabeasDataRequestSummary,
  type HabeasDataUpdateRequest,
  type PaginatedAlliedOrganizationList,
  type PaginatedContactList,
  type PaginatedContactTagList,
  type PaginatedCustomFieldDefinitionList,
  type PaginatedHabeasDataRequestList,
  type PatchedContactRequest,
  type UserOption,
  unwrapArray,
} from "./types";

function cleanQuery<T extends Record<string, unknown>>(obj: T): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};
  for (const [k, v] of Object.entries(obj)) {
    if (v !== undefined && v !== null && v !== "") {
      out[k] = v as string | number | boolean;
    }
  }
  return out;
}

async function downloadAuthenticatedBlob(pathWithQuery: string, fallbackFilename: string) {
  const exec = (token: string | null) =>
    fetch(`${API_BASE_URL}${pathWithQuery}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });

  let res = await exec(useAuthStore.getState().accessToken);
  if (res.status === 401) {
    const refreshToken = useAuthStore.getState().refreshToken;
    if (refreshToken) {
      const refreshRes = await fetch(`${API_BASE_URL}/api/core/auth/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh: refreshToken }),
      });
      if (refreshRes.ok) {
        const tokens = (await refreshRes.json()) as { access: string; refresh: string };
        useAuthStore.getState().setTokens(tokens.access, tokens.refresh);
        res = await exec(tokens.access);
      } else {
        useAuthStore.getState().clearSession();
      }
    }
  }

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw { ...errBody, status: res.status };
  }

  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = /filename="?([^"]+)"?/i.exec(disposition);
  const filename = match?.[1] || fallbackFilename;

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function listContacts(filters: ContactFilters): Promise<PaginatedContactList> {
  const query = cleanQuery({
    page: filters.page ?? 1,
    page_size: filters.page_size ?? 25,
    search: filters.search?.trim(),
    etiqueta: filters.etiqueta,
    habeas_data_estado: filters.habeas_data_estado,
    organizacion_aliada: filters.organizacion_aliada,
    propietario: filters.propietario,
    incluir_archivados: filters.incluir_archivados ? "true" : undefined,
    activo: filters.activo,
  });
  const { data, error } = await apiClient.GET("/api/contacts/contactos/", {
    params: { query: query as unknown as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function getContact360(id: number): Promise<Contact360> {
  const { data, error } = await apiClient.GET("/api/contacts/contactos/{id}/360/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function createContact(body: ContactRequest): Promise<Contact> {
  const { data, error } = await apiClient.POST("/api/contacts/contactos/", { body });
  if (error || !data) throw error;
  return data;
}

export async function updateContact(id: number, body: PatchedContactRequest): Promise<Contact> {
  const { data, error } = await apiClient.PATCH("/api/contacts/contactos/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function archiveContact(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/contacts/contactos/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

export async function restoreContact(id: number): Promise<Contact> {
  const { data, error } = await apiClient.POST("/api/contacts/contactos/{id}/restaurar/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function listHabeasDataHistory(contactId: number): Promise<HabeasDataRecord[]> {
  const { data, error } = await apiClient.GET("/api/contacts/contactos/{id}/habeas-data/", {
    params: { path: { id: contactId } },
  });
  if (error) throw error;
  return unwrapArray<HabeasDataRecord>(data as HabeasDataRecord[] | { results?: HabeasDataRecord[] });
}

export async function updateHabeasData(
  contactId: number,
  body: HabeasDataUpdateRequest,
): Promise<HabeasDataRecord> {
  const { data, error } = await apiClient.POST("/api/contacts/contactos/{id}/habeas-data/", {
    params: { path: { id: contactId } },
    body,
  });
  if (error || !data) throw error;
  return data as unknown as HabeasDataRecord;
}

export async function exportContactsFile(formato: "xlsx" | "csv", filters: ContactFilters) {
  const params = new URLSearchParams();
  params.set("formato", formato);
  const cleaned = cleanQuery({
    search: filters.search?.trim(),
    etiqueta: filters.etiqueta,
    habeas_data_estado: filters.habeas_data_estado,
    organizacion_aliada: filters.organizacion_aliada,
    propietario: filters.propietario,
    incluir_archivados: filters.incluir_archivados ? "true" : undefined,
    activo: filters.activo,
  });
  for (const [k, v] of Object.entries(cleaned)) {
    params.set(k, String(v));
  }
  await downloadAuthenticatedBlob(
    `/api/contacts/contactos/exportar/?${params.toString()}`,
    `contactos.${formato}`,
  );
}

export async function downloadImportTemplate(formato: "xlsx" | "csv") {
  await downloadAuthenticatedBlob(
    `/api/contacts/contactos/plantilla-importacion/?formato=${formato}`,
    `plantilla_contactos.${formato}`,
  );
}

export async function importContactsFile(
  file: File,
  actualizarExistentes: boolean,
): Promise<ContactImportResult> {
  const formData = new FormData();
  formData.append("archivo", file);
  formData.append("actualizar_existentes", actualizarExistentes ? "true" : "false");
  return apiRequestFormData<ContactImportResult>(
    "/api/contacts/contactos/importar/",
    "POST",
    formData,
  );
}

// Organizaciones aliadas
export async function listAlliedOrgs(
  filters: AlliedOrgFilters = {},
): Promise<PaginatedAlliedOrganizationList> {
  const query = cleanQuery({
    page: filters.page ?? 1,
    page_size: filters.page_size ?? 25,
    search: filters.search?.trim(),
    tipo: filters.tipo,
    activo: filters.activo,
  });
  const { data, error } = await apiClient.GET("/api/contacts/organizaciones-aliadas/", {
    params: { query: query as unknown as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function createAlliedOrg(body: AlliedOrganizationRequest): Promise<AlliedOrganization> {
  const { data, error } = await apiClient.POST("/api/contacts/organizaciones-aliadas/", { body });
  if (error || !data) throw error;
  return data;
}

export async function updateAlliedOrg(
  id: number,
  body: Partial<AlliedOrganizationRequest>,
): Promise<AlliedOrganization> {
  const { data, error } = await apiClient.PATCH("/api/contacts/organizaciones-aliadas/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteAlliedOrg(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/contacts/organizaciones-aliadas/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

// Etiquetas
export async function listContactTags(search = ""): Promise<PaginatedContactTagList> {
  const query = cleanQuery({ page_size: 100, search: search.trim() });
  const { data, error } = await apiClient.GET("/api/contacts/etiquetas/", {
    params: { query: query as unknown as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function createContactTag(body: ContactTagRequest): Promise<ContactTag> {
  const { data, error } = await apiClient.POST("/api/contacts/etiquetas/", { body });
  if (error || !data) throw error;
  return data;
}

export async function updateContactTag(
  id: number,
  body: Partial<ContactTagRequest>,
): Promise<ContactTag> {
  const { data, error } = await apiClient.PATCH("/api/contacts/etiquetas/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteContactTag(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/contacts/etiquetas/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

// Campos dinámicos
export async function listCustomFieldDefinitions(
  entidad?: CustomFieldEntidad,
  activo?: boolean,
): Promise<PaginatedCustomFieldDefinitionList> {
  const query = cleanQuery({
    page_size: 100,
    entidad,
    activo: activo === undefined ? undefined : activo ? "true" : "false",
  });
  const { data, error } = await apiClient.GET("/api/contacts/campos-dinamicos/", {
    params: { query: query as unknown as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function createCustomFieldDefinition(
  body: CustomFieldDefinitionRequest,
): Promise<CustomFieldDefinition> {
  const { data, error } = await apiClient.POST("/api/contacts/campos-dinamicos/", { body });
  if (error || !data) throw error;
  return data;
}

export async function updateCustomFieldDefinition(
  id: number,
  body: Partial<CustomFieldDefinitionRequest>,
): Promise<CustomFieldDefinition> {
  const { data, error } = await apiClient.PATCH("/api/contacts/campos-dinamicos/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteCustomFieldDefinition(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/contacts/campos-dinamicos/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

// Catálogo de usuarios activos (para asignar propietario)
export async function listActiveUsers(): Promise<UserOption[]> {
  const { data, error } = await apiClient.GET("/api/core/usuarios/", {
    params: { query: { page_size: 100 } },
  });
  if (error || !data) return [];
  return data.results.filter((u) => u.is_active !== false);
}

// Solicitudes Habeas Data (ARCO)
export async function exportContactFullData(contactId: number, formato: "json" | "csv") {
  await downloadAuthenticatedBlob(
    `/api/contacts/contactos/${contactId}/exportar-datos/?formato=${formato}`,
    `habeas_data_contacto_${contactId}.${formato}`,
  );
}

export async function listHabeasRequests(
  filters: HabeasDataRequestFilters = {},
): Promise<PaginatedHabeasDataRequestList> {
  const query = cleanQuery({
    page: filters.page ?? 1,
    page_size: filters.page_size ?? 25,
    search: filters.search?.trim(),
    tipo: filters.tipo,
    estado: filters.estado,
    contacto: filters.contacto,
    vencidas: filters.vencidas ? "true" : undefined,
  });
  const { data, error } = await apiClient.GET("/api/contacts/solicitudes-habeas-data/", {
    params: { query: query as unknown as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function getHabeasRequestsSummary(): Promise<HabeasDataRequestSummary> {
  const { data, error } = await apiClient.GET("/api/contacts/solicitudes-habeas-data/resumen/");
  if (error || !data) throw error;
  return data;
}

export async function createHabeasRequest(
  body: HabeasDataRequestCreate,
): Promise<HabeasDataRequest> {
  const { data, error } = await apiClient.POST("/api/contacts/solicitudes-habeas-data/", { body });
  if (error || !data) throw error;
  return data;
}

export async function approveHabeasRequest(
  id: number,
  body: HabeasDataRequestDecision,
): Promise<HabeasDataRequest> {
  const { data, error } = await apiClient.POST(
    "/api/contacts/solicitudes-habeas-data/{id}/aprobar/",
    {
      params: { path: { id } },
      body,
    },
  );
  if (error || !data) throw error;
  return data;
}

export async function rejectHabeasRequest(
  id: number,
  body: HabeasDataRequestReject,
): Promise<HabeasDataRequest> {
  const { data, error } = await apiClient.POST(
    "/api/contacts/solicitudes-habeas-data/{id}/rechazar/",
    {
      params: { path: { id } },
      body,
    },
  );
  if (error || !data) throw error;
  return data;
}

export async function cancelHabeasRequest(
  id: number,
  body: HabeasDataRequestDecision,
): Promise<HabeasDataRequest> {
  const { data, error } = await apiClient.POST(
    "/api/contacts/solicitudes-habeas-data/{id}/cancelar/",
    {
      params: { path: { id } },
      body,
    },
  );
  if (error || !data) throw error;
  return data;
}

export async function executeHabeasRequest(
  id: number,
  body: HabeasDataRequestExecute = {},
): Promise<HabeasDataRequest> {
  const { data, error } = await apiClient.POST(
    "/api/contacts/solicitudes-habeas-data/{id}/ejecutar/",
    {
      params: { path: { id } },
      body,
    },
  );
  if (error || !data) throw error;
  return data;
}

export async function downloadHabeasRequestExport(id: number, formato: "json" | "csv") {
  await downloadAuthenticatedBlob(
    `/api/contacts/solicitudes-habeas-data/${id}/descargar/?formato=${formato}`,
    `habeas_data_solicitud_${id}.${formato}`,
  );
}

export async function getDuplicateGroups(): Promise<DuplicateGroup[]> {
  const { data, error } = await apiClient.GET("/api/contacts/contactos/duplicados/");
  if (error || !data) throw error;
  return data;
}

export async function mergeContacts(principal: number, duplicados: number[]): Promise<Contact> {
  const { data, error } = await apiClient.POST("/api/contacts/contactos/fusionar/", {
    body: { principal, duplicados },
  });
  if (error || !data) throw error;
  return data;
}

export async function getContactTimeline(id: number): Promise<ContactTimelineEvent[]> {
  const { data, error } = await apiClient.GET("/api/contacts/contactos/{id}/linea-tiempo/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}
