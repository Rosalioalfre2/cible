import type { components } from "@/types/crm.api";

export type Channel = components["schemas"]["Channel"];
export type ChannelRequest = components["schemas"]["ChannelRequest"];
export type PatchedChannelRequest = components["schemas"]["PatchedChannelRequest"];
export type ChannelTipo = Channel["tipo"];
export type ChannelEstado = NonNullable<Channel["estado"]>;
export type ChannelTestResponse = components["schemas"]["ChannelTestResponse"];
export type EvolutionQRResponse = components["schemas"]["EvolutionQRResponse"];
export type OutboundCapture = components["schemas"]["OutboundCapture"];
export type WebhookEventLog = components["schemas"]["WebhookEventLog"];
export type Department = components["schemas"]["Department"];
export type EmailAccount = components["schemas"]["EmailAccount"];
export type EmailAccountRequest = components["schemas"]["EmailAccountRequest"];
export type PatchedEmailAccountRequest = components["schemas"]["PatchedEmailAccountRequest"];
export type EmailProveedor = NonNullable<EmailAccount["proveedor"]>;
export type EmailAccountEstado = NonNullable<EmailAccount["estado"]>;
export type EmailTemplate = components["schemas"]["EmailTemplate"];
export type EmailTemplateRequest = components["schemas"]["EmailTemplateRequest"];
export type PatchedEmailTemplateRequest = components["schemas"]["PatchedEmailTemplateRequest"];
export type EmailOAuthStartResponse = components["schemas"]["EmailOAuthStartResponse"];
export type EmailOAuthCallbackResponse = components["schemas"]["EmailOAuthCallbackResponse"];
export type EmailSyncResponse = components["schemas"]["EmailSyncResponse"];
export type EmailTemplateRenderResponse = components["schemas"]["EmailTemplateRenderResponse"];
export type TelegramWebhookRegisterResponse = components["schemas"]["TelegramWebhookRegisterResponse"];

export type DayKey = "mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun";

export interface DaySchedule {
  cerrado: boolean;
  inicio: string;
  fin: string;
}

export interface HorarioAtencion {
  activo: boolean;
  zona_horaria: string;
  dias: Record<DayKey, DaySchedule>;
}

export interface ChannelFilters {
  search?: string;
  tipo?: ChannelTipo | "";
  estado?: ChannelEstado | "";
  activo?: "true" | "false" | "";
  page?: number;
  page_size?: number;
}

export interface WebhookInfoResponse {
  canal_id: number;
  tipo: ChannelTipo;
  webhook_url: string;
  webhook_public_token: string;
  verify_token_masked: string;
  tiene_app_secret: boolean;
}

export interface ConnectionStateResponse {
  canal_id?: number;
  tipo?: string;
  estado?: string;
  state?: string;
  instance?: string;
  ultimo_webhook_en?: string | null;
  ultimo_error?: string;
  captured?: boolean;
  mode?: string;
}

export const CHANNEL_TYPE_META: Record<
  ChannelTipo,
  {
    label: string;
    shortLabel: string;
    color: string;
    externalIdLabel: string;
    externalIdHelp: string;
    supportsMeta: boolean;
    supportsQr: boolean;
    supportsWebchat: boolean;
    supportsTelegram: boolean;
    supportsEmail: boolean;
  }
> = {
  whatsapp_cloud: {
    label: "WhatsApp Cloud API (Oficial)",
    shortLabel: "WA Oficial",
    color: "#16a34a",
    externalIdLabel: "Phone Number ID (Meta)",
    externalIdHelp: "ID numérico del número registrado en Meta WhatsApp Business.",
    supportsMeta: true,
    supportsQr: false,
    supportsWebchat: false,
    supportsTelegram: false,
    supportsEmail: false,
  },
  whatsapp_qr: {
    label: "WhatsApp Business QR (Evolution)",
    shortLabel: "WA QR",
    color: "#059669",
    externalIdLabel: "Nombre de instancia Evolution",
    externalIdHelp: "Identificador de instancia en Evolution API (si se omite se genera al conectar QR).",
    supportsMeta: false,
    supportsQr: true,
    supportsWebchat: false,
    supportsTelegram: false,
    supportsEmail: false,
  },
  instagram: {
    label: "Instagram (DM y Comentarios)",
    shortLabel: "Instagram",
    color: "#db2777",
    externalIdLabel: "Instagram Account ID",
    externalIdHelp: "ID de la cuenta profesional de Instagram vinculada a Meta.",
    supportsMeta: true,
    supportsQr: false,
    supportsWebchat: false,
    supportsTelegram: false,
    supportsEmail: false,
  },
  messenger: {
    label: "Facebook Messenger",
    shortLabel: "Messenger",
    color: "#2563eb",
    externalIdLabel: "Facebook Page ID",
    externalIdHelp: "ID numérico de la Página de Facebook.",
    supportsMeta: true,
    supportsQr: false,
    supportsWebchat: false,
    supportsTelegram: false,
    supportsEmail: false,
  },
  webchat: {
    label: "Chat Web Embebible",
    shortLabel: "Chat Web",
    color: "#7c3aed",
    externalIdLabel: "Identificador del Widget",
    externalIdHelp: "Opcional. Si se deja vacío se asigna automáticamente el token público.",
    supportsMeta: false,
    supportsQr: false,
    supportsWebchat: true,
    supportsTelegram: false,
    supportsEmail: false,
  },
  telegram: {
    label: "Telegram Bot",
    shortLabel: "Telegram",
    color: "#0ea5e9",
    externalIdLabel: "Bot ID (opcional)",
    externalIdHelp: "ID numérico del bot en Telegram (se completa automáticamente al probar).",
    supportsMeta: false,
    supportsQr: false,
    supportsWebchat: false,
    supportsTelegram: true,
    supportsEmail: false,
  },
  email: {
    label: "Correo Electrónico",
    shortLabel: "Correo",
    color: "#ea580c",
    externalIdLabel: "Dirección de correo",
    externalIdHelp: "Cuenta gestionada desde Configuración → Canales → Correo.",
    supportsMeta: false,
    supportsQr: false,
    supportsWebchat: false,
    supportsTelegram: false,
    supportsEmail: true,
  },
};

export const EMAIL_PROVIDER_META: Record<
  EmailProveedor,
  { label: string; shortLabel: string; color: string; isOAuth: boolean }
> = {
  imap_smtp: {
    label: "IMAP / SMTP Genérico",
    shortLabel: "IMAP/SMTP",
    color: "#0284c7",
    isOAuth: false,
  },
  gmail: {
    label: "Google Gmail (OAuth 2.0)",
    shortLabel: "Gmail OAuth",
    color: "#dc2626",
    isOAuth: true,
  },
  graph: {
    label: "Microsoft 365 / Graph (OAuth 2.0)",
    shortLabel: "Microsoft Graph",
    color: "#2563eb",
    isOAuth: true,
  },
};

export const EMAIL_STATUS_META: Record<
  EmailAccountEstado,
  { label: string; color: "success" | "warning" | "error" | "default" }
> = {
  conectado: { label: "Conectado", color: "success" },
  pendiente_oauth: { label: "Pendiente OAuth", color: "warning" },
  desconectado: { label: "Desconectado", color: "default" },
  error: { label: "Error", color: "error" },
};

export const CHANNEL_STATUS_META: Record<
  ChannelEstado,
  { label: string; color: "success" | "warning" | "error" | "default" }
> = {
  conectado: { label: "Conectado", color: "success" },
  pendiente_qr: { label: "Pendiente QR", color: "warning" },
  desconectado: { label: "Desconectado", color: "default" },
  error: { label: "Error", color: "error" },
};

export const DAY_LABELS: Record<DayKey, string> = {
  mon: "Lunes",
  tue: "Martes",
  wed: "Miércoles",
  thu: "Jueves",
  fri: "Viernes",
  sat: "Sábado",
  sun: "Domingo",
};

export const DEFAULT_HORARIO: HorarioAtencion = {
  activo: false,
  zona_horaria: "America/El_Salvador",
  dias: {
    mon: { cerrado: false, inicio: "08:00", fin: "17:00" },
    tue: { cerrado: false, inicio: "08:00", fin: "17:00" },
    wed: { cerrado: false, inicio: "08:00", fin: "17:00" },
    thu: { cerrado: false, inicio: "08:00", fin: "17:00" },
    fri: { cerrado: false, inicio: "08:00", fin: "17:00" },
    sat: { cerrado: true, inicio: "08:00", fin: "12:00" },
    sun: { cerrado: true, inicio: "08:00", fin: "12:00" },
  },
};

export function parseHorarioAtencion(raw: unknown): HorarioAtencion {
  if (!raw || typeof raw !== "object") {
    return structuredClone(DEFAULT_HORARIO);
  }
  const obj = raw as Record<string, unknown>;
  const rawDias = (obj.dias && typeof obj.dias === "object" ? obj.dias : {}) as Record<
    string,
    Partial<DaySchedule> | undefined
  >;
  const dias = {} as Record<DayKey, DaySchedule>;
  for (const key of Object.keys(DEFAULT_HORARIO.dias) as DayKey[]) {
    const fallback = DEFAULT_HORARIO.dias[key];
    const current = rawDias[key];
    dias[key] = {
      cerrado: typeof current?.cerrado === "boolean" ? current.cerrado : fallback.cerrado,
      inicio: typeof current?.inicio === "string" && current.inicio ? current.inicio : fallback.inicio,
      fin: typeof current?.fin === "string" && current.fin ? current.fin : fallback.fin,
    };
  }
  return {
    activo: Boolean(obj.activo),
    zona_horaria:
      typeof obj.zona_horaria === "string" && obj.zona_horaria.trim()
        ? obj.zona_horaria
        : DEFAULT_HORARIO.zona_horaria,
    dias,
  };
}
