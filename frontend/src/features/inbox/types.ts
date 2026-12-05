import type { components } from "@/types/crm.api";

export type Conversation = components["schemas"]["Conversation"];
export type ConversationRequest = components["schemas"]["ConversationRequest"];
export type PatchedConversationRequest = components["schemas"]["PatchedConversationRequest"];
export type ConversationEstado = components["schemas"]["ConversationEstadoEnum"];
export type ConversationPrioridad = components["schemas"]["PrioridadBaaEnum"];
export type Message = components["schemas"]["Message"];
export type MessageTipo = components["schemas"]["MessageTipoEnum"];
export type SendMessageTipo = components["schemas"]["SendMessageRequestTipoEnum"];
export type InternalNote = components["schemas"]["InternalNote"];
export type QuickReply = components["schemas"]["QuickReply"];
export type QuickReplyRequest = components["schemas"]["QuickReplyRequest"];
export type AssignConversationRequest = components["schemas"]["AssignConversationRequest"];
export type PauseBotRequest = components["schemas"]["PauseBotRequest"];
export type UserItem = components["schemas"]["User"];
export type DepartmentItem = components["schemas"]["Department"];
export type ChannelItem = components["schemas"]["Channel"];
export type Contact360 = components["schemas"]["Contact360"];

export interface Ventana24hStatus {
  aplica_ventana: boolean;
  abierta: boolean;
  expira_en: string | null;
  segundos_restantes: number;
  requiere_plantilla: boolean;
}

export interface SlaEstadoStatus {
  tiene_sla: boolean;
  estado: "sin_sla" | "en_tiempo" | "en_riesgo" | "incumplido" | "cumplido";
  incumplido: boolean;
  primera_respuesta_cumplida: boolean;
  primera_respuesta_vence_en: string | null;
  resolucion_vence_en: string | null;
  segundos_restantes_primera_respuesta: number | null;
  segundos_restantes_resolucion: number | null;
}

export interface InboxResumen {
  abiertas: number;
  pendientes: number;
  resueltas: number;
  sin_asignar: number;
  mias: number;
  con_no_leidos: number;
  bot_pausado: number;
  sla_incumplido: number;
}

export interface MentionDetail {
  id: number;
  email: string;
  nombre_completo: string;
}

export type ScopeFilter = "todas" | "mias" | "sin_asignar";

export interface InboxFilters {
  scope: ScopeFilter;
  search: string;
  estado: ConversationEstado | "";
  tipo_canal: string;
  canal: number | "";
  departamento: number | "";
  prioridad: ConversationPrioridad | "";
  bot_pausado: "true" | "";
  sla_incumplido: "true" | "";
  page: number;
}

export type SseConnectionStatus = "connecting" | "connected" | "reconnecting" | "disconnected";

export interface InboxSseEnvelope {
  id?: string;
  event: string;
  organizacion_id?: number;
  data?: {
    conversacion_id?: number;
    mensaje_id?: number;
    nota_id?: number;
    autor_id?: number;
    autor_nombre?: string;
    direccion?: string;
    contenido?: string;
    mencionados_ids?: number[];
    [key: string]: unknown;
  };
}

export const ESTADO_META: Record<
  ConversationEstado,
  { label: string; color: "success" | "warning" | "info" | "default" }
> = {
  abierta: { label: "Abierta", color: "success" },
  pendiente: { label: "Pendiente", color: "warning" },
  resuelta: { label: "Resuelta", color: "info" },
  cerrada: { label: "Cerrada", color: "default" },
};

export const PRIORIDAD_META: Record<
  ConversationPrioridad,
  { label: string; color: "default" | "info" | "warning" | "error" }
> = {
  baja: { label: "Baja", color: "default" },
  normal: { label: "Normal", color: "info" },
  alta: { label: "Alta", color: "warning" },
  urgente: { label: "Urgente", color: "error" },
};

export const SLA_ESTADO_META: Record<
  SlaEstadoStatus["estado"],
  { label: string; color: "default" | "success" | "warning" | "error" | "info" }
> = {
  sin_sla: { label: "Sin SLA", color: "default" },
  en_tiempo: { label: "SLA en tiempo", color: "success" },
  en_riesgo: { label: "SLA en riesgo", color: "warning" },
  incumplido: { label: "SLA incumplido", color: "error" },
  cumplido: { label: "SLA cumplido", color: "info" },
};

export function parseVentana24h(raw: unknown): Ventana24hStatus {
  if (!raw || typeof raw !== "object") {
    return {
      aplica_ventana: false,
      abierta: true,
      expira_en: null,
      segundos_restantes: 0,
      requiere_plantilla: false,
    };
  }
  const obj = raw as Record<string, unknown>;
  return {
    aplica_ventana: Boolean(obj.aplica_ventana),
    abierta: typeof obj.abierta === "boolean" ? obj.abierta : true,
    expira_en: typeof obj.expira_en === "string" ? obj.expira_en : null,
    segundos_restantes: typeof obj.segundos_restantes === "number" ? obj.segundos_restantes : 0,
    requiere_plantilla: Boolean(obj.requiere_plantilla),
  };
}

export function parseSlaEstado(raw: unknown): SlaEstadoStatus {
  if (!raw || typeof raw !== "object") {
    return {
      tiene_sla: false,
      estado: "sin_sla",
      incumplido: false,
      primera_respuesta_cumplida: false,
      primera_respuesta_vence_en: null,
      resolucion_vence_en: null,
      segundos_restantes_primera_respuesta: null,
      segundos_restantes_resolucion: null,
    };
  }
  const obj = raw as Record<string, unknown>;
  const validStates = new Set(["sin_sla", "en_tiempo", "en_riesgo", "incumplido", "cumplido"]);
  const estado =
    typeof obj.estado === "string" && validStates.has(obj.estado)
      ? (obj.estado as SlaEstadoStatus["estado"])
      : "sin_sla";
  return {
    tiene_sla: Boolean(obj.tiene_sla),
    estado,
    incumplido: Boolean(obj.incumplido),
    primera_respuesta_cumplida: Boolean(obj.primera_respuesta_cumplida),
    primera_respuesta_vence_en:
      typeof obj.primera_respuesta_vence_en === "string" ? obj.primera_respuesta_vence_en : null,
    resolucion_vence_en: typeof obj.resolucion_vence_en === "string" ? obj.resolucion_vence_en : null,
    segundos_restantes_primera_respuesta:
      typeof obj.segundos_restantes_primera_respuesta === "number"
        ? obj.segundos_restantes_primera_respuesta
        : null,
    segundos_restantes_resolucion:
      typeof obj.segundos_restantes_resolucion === "number" ? obj.segundos_restantes_resolucion : null,
  };
}

export function parseMentions(raw: unknown): MentionDetail[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
    .map((item) => ({
      id: Number(item.id ?? 0),
      email: String(item.email ?? ""),
      nombre_completo: String(item.nombre_completo ?? item.email ?? ""),
    }));
}

export function parseTags(raw: unknown): string[] {
  if (!Array.isArray(raw)) return [];
  return raw.filter((x): x is string => typeof x === "string" && x.trim().length > 0);
}

export function formatRemainingDuration(seconds: number): string {
  if (seconds <= 0) return "0m";
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  if (hrs >= 24) {
    const days = Math.floor(hrs / 24);
    const remHrs = hrs % 24;
    return `${days}d ${remHrs}h`;
  }
  if (hrs > 0) return `${hrs}h ${mins}m`;
  return `${Math.max(1, mins)}m`;
}

export function computeLiveWindowRemaining(ventana: Ventana24hStatus, nowMs: number): number {
  if (!ventana.aplica_ventana) return 0;
  if (ventana.expira_en) {
    const diff = Math.floor((new Date(ventana.expira_en).getTime() - nowMs) / 1000);
    return Math.max(0, diff);
  }
  return Math.max(0, ventana.segundos_restantes);
}
