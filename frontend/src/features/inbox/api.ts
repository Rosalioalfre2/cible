import { apiClient, apiRequestFormData } from "@/lib/api";
import type {
  AssignConversationRequest,
  ChannelItem,
  Contact360,
  Conversation,
  ConversationRequest,
  DepartmentItem,
  InboxFilters,
  InboxResumen,
  InternalNote,
  Message,
  PatchedConversationRequest,
  PauseBotRequest,
  QuickReply,
  QuickReplyRequest,
  SendMessageTipo,
  UserItem,
} from "./types";

function cleanParams(obj: Record<string, unknown>): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};
  for (const [k, v] of Object.entries(obj)) {
    if (v !== undefined && v !== null && v !== "") {
      out[k] = v as string | number | boolean;
    }
  }
  return out;
}

export async function fetchConversations(filters: InboxFilters) {
  const query = cleanParams({
    page: filters.page,
    page_size: 30,
    search: filters.search.trim(),
    estado: filters.estado,
    tipo_canal: filters.tipo_canal,
    canal: filters.canal,
    departamento: filters.departamento,
    prioridad: filters.prioridad,
    mios: filters.scope === "mias" ? "true" : "",
    sin_asignar: filters.scope === "sin_asignar" ? "true" : "",
    bot_pausado: filters.bot_pausado,
    sla_incumplido: filters.sla_incumplido,
  });

  const { data, error } = await apiClient.GET("/api/inbox/conversaciones/", {
    params: { query: query as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function fetchConversationById(id: number): Promise<Conversation> {
  const { data, error } = await apiClient.GET("/api/inbox/conversaciones/{id}/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function createConversation(body: ConversationRequest): Promise<Conversation> {
  const { data, error } = await apiClient.POST("/api/inbox/conversaciones/", {
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function patchConversation(
  id: number,
  body: PatchedConversationRequest,
): Promise<Conversation> {
  const { data, error } = await apiClient.PATCH("/api/inbox/conversaciones/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function fetchInboxResumen(): Promise<InboxResumen> {
  const { data, error } = await apiClient.GET("/api/inbox/conversaciones/resumen/");
  if (error || !data) throw error;
  return {
    abiertas: Number(data.abiertas ?? 0),
    pendientes: Number(data.pendientes ?? 0),
    resueltas: Number(data.resueltas ?? 0),
    sin_asignar: Number(data.sin_asignar ?? 0),
    mias: Number(data.mias ?? 0),
    con_no_leidos: Number(data.con_no_leidos ?? 0),
    bot_pausado: Number(data.bot_pausado ?? 0),
    sla_incumplido: Number(data.sla_incumplido ?? 0),
  };
}

export async function fetchConversationMessages(id: number, page = 1, pageSize = 100): Promise<Message[]> {
  const { data, error } = await apiClient.GET("/api/inbox/conversaciones/{id}/mensajes/", {
    params: { path: { id }, query: { page, page_size: pageSize } },
  });
  if (error || !data) throw error;
  if (Array.isArray(data)) return data as unknown as Message[];
  return (data as { results?: Message[] }).results ?? [];
}

export async function sendConversationMessage(
  id: number,
  payload: {
    tipo: SendMessageTipo;
    contenido?: string;
    archivo?: File | null;
    media_url?: string;
    metadata?: Record<string, unknown>;
    pausar_bot?: boolean;
  },
): Promise<Message> {
  if (payload.archivo) {
    const fd = new FormData();
    fd.append("tipo", payload.tipo);
    fd.append("contenido", payload.contenido ?? "");
    fd.append("archivo", payload.archivo);
    if (payload.pausar_bot) fd.append("pausar_bot", "true");
    if (payload.metadata && Object.keys(payload.metadata).length > 0) {
      fd.append("metadata", JSON.stringify(payload.metadata));
    }
    return apiRequestFormData<Message>(`/api/inbox/conversaciones/${id}/mensajes/`, "POST", fd);
  }

  const { data, error } = await apiClient.POST("/api/inbox/conversaciones/{id}/mensajes/", {
    params: { path: { id } },
    body: {
      tipo: payload.tipo,
      contenido: payload.contenido ?? "",
      media_url: payload.media_url ?? "",
      metadata: payload.metadata ?? {},
      pausar_bot: Boolean(payload.pausar_bot),
    },
  });
  if (error || !data) throw error;
  return data as unknown as Message;
}

export async function markConversationRead(id: number): Promise<Conversation> {
  const { data, error } = await apiClient.POST("/api/inbox/conversaciones/{id}/leer/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function assignConversation(
  id: number,
  body: AssignConversationRequest,
): Promise<Conversation> {
  const { data, error } = await apiClient.POST("/api/inbox/conversaciones/{id}/asignar/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function pauseConversationBot(
  id: number,
  body: PauseBotRequest,
): Promise<Conversation> {
  const { data, error } = await apiClient.POST("/api/inbox/conversaciones/{id}/pausar-bot/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function resumeConversationBot(id: number): Promise<Conversation> {
  const { data, error } = await apiClient.POST("/api/inbox/conversaciones/{id}/reanudar-bot/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function resolveConversation(id: number): Promise<Conversation> {
  const { data, error } = await apiClient.POST("/api/inbox/conversaciones/{id}/resolver/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function reopenConversation(id: number): Promise<Conversation> {
  const { data, error } = await apiClient.POST("/api/inbox/conversaciones/{id}/reabrir/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function fetchInternalNotes(id: number): Promise<InternalNote[]> {
  const { data, error } = await apiClient.GET("/api/inbox/conversaciones/{id}/notas/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  if (Array.isArray(data)) return data as unknown as InternalNote[];
  return (data as { results?: InternalNote[] }).results ?? [];
}

export async function createInternalNote(
  id: number,
  body: { contenido: string; menciones_ids?: number[] },
): Promise<InternalNote> {
  const { data, error } = await apiClient.POST("/api/inbox/conversaciones/{id}/notas/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data as unknown as InternalNote;
}

export async function fetchQuickReplies(params: { search?: string; activo?: "true" | "false" | "" } = {}) {
  const query = cleanParams({
    page_size: 100,
    search: params.search?.trim(),
    activo: params.activo,
  });
  const { data, error } = await apiClient.GET("/api/inbox/respuestas-rapidas/", {
    params: { query: query as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data.results;
}

export async function createQuickReply(body: QuickReplyRequest): Promise<QuickReply> {
  const { data, error } = await apiClient.POST("/api/inbox/respuestas-rapidas/", {
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function updateQuickReply(id: number, body: Partial<QuickReplyRequest>): Promise<QuickReply> {
  const { data, error } = await apiClient.PATCH("/api/inbox/respuestas-rapidas/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteQuickReply(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/inbox/respuestas-rapidas/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

export async function renderQuickReply(
  id: number,
  conversacionId?: number | null,
): Promise<{ atajo: string; contenido_renderizado: string }> {
  const { data, error } = await apiClient.POST("/api/inbox/respuestas-rapidas/{id}/render/", {
    params: { path: { id } },
    body: { conversacion_id: conversacionId ?? null },
  });
  if (error || !data) throw error;
  return {
    atajo: String(data.atajo ?? ""),
    contenido_renderizado: String(data.contenido_renderizado ?? ""),
  };
}

export async function fetchInboxChannels(): Promise<ChannelItem[]> {
  const { data, error } = await apiClient.GET("/api/channels/canales/", {
    params: { query: { page_size: 100 } },
  });
  if (error || !data) throw error;
  return data.results;
}

export async function fetchInboxDepartments(): Promise<DepartmentItem[]> {
  const { data, error } = await apiClient.GET("/api/core/departamentos/", {
    params: { query: { page_size: 100 } },
  });
  if (error || !data) throw error;
  return data.results;
}

export async function fetchInboxUsers(): Promise<UserItem[]> {
  const { data, error } = await apiClient.GET("/api/core/usuarios/", {
    params: { query: { page_size: 100 } },
  });
  if (error || !data) throw error;
  return data.results;
}

export async function fetchContact360(contactId: number): Promise<Contact360> {
  const { data, error } = await apiClient.GET("/api/contacts/contactos/{id}/360/", {
    params: { path: { id: contactId } },
  });
  if (error || !data) throw error;
  return data;
}

export async function fetchApprovedTemplates(canalId: number) {
  const { data, error } = await apiClient.GET("/api/campanas/plantillas/", {
    params: { query: { page_size: 200 } },
  });
  if (error || !data) throw error;
  return data.results.filter((t) => t.canal === canalId && t.estado.toUpperCase() === "APPROVED");
}
