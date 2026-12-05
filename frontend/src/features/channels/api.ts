import { apiClient } from "@/lib/api";
import type {
  Channel,
  ChannelFilters,
  ChannelRequest,
  ChannelTestResponse,
  ConnectionStateResponse,
  EmailAccount,
  EmailAccountRequest,
  EmailOAuthCallbackResponse,
  EmailOAuthStartResponse,
  EmailSyncResponse,
  EmailTemplate,
  EmailTemplateRenderResponse,
  EmailTemplateRequest,
  EvolutionQRResponse,
  PatchedChannelRequest,
  PatchedEmailAccountRequest,
  PatchedEmailTemplateRequest,
  TelegramWebhookRegisterResponse,
  WebhookInfoResponse,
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

export async function fetchChannels(filters: ChannelFilters = {}) {
  const query = cleanParams({
    page: filters.page ?? 1,
    page_size: filters.page_size ?? 50,
    search: filters.search?.trim(),
    tipo: filters.tipo,
    estado: filters.estado,
    activo: filters.activo,
  });
  const { data, error } = await apiClient.GET("/api/channels/canales/", {
    params: {
      query: query as { page?: number; page_size?: number },
    },
  });
  if (error || !data) throw error;
  return data;
}

export async function createChannel(body: ChannelRequest): Promise<Channel> {
  const { data, error } = await apiClient.POST("/api/channels/canales/", {
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function updateChannel(id: number, body: PatchedChannelRequest): Promise<Channel> {
  const { data, error } = await apiClient.PATCH("/api/channels/canales/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteChannel(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/channels/canales/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

export async function testChannel(id: number): Promise<ChannelTestResponse> {
  const { data, error } = await apiClient.POST("/api/channels/canales/{id}/probar/", {
    params: { path: { id } },
  });
  if (error) throw error;
  if (!data) throw new Error("Sin respuesta al probar el canal.");
  return data;
}

export async function connectChannelQr(id: number): Promise<EvolutionQRResponse> {
  const { data, error } = await apiClient.POST("/api/channels/canales/{id}/conectar-qr/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function fetchChannelConnectionState(id: number): Promise<ConnectionStateResponse> {
  const { data, error } = await apiClient.GET("/api/channels/canales/{id}/estado-conexion/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data as unknown as ConnectionStateResponse;
}

export async function disconnectChannel(id: number): Promise<{ detail?: string; estado?: string }> {
  const { data, error } = await apiClient.POST("/api/channels/canales/{id}/desconectar/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data as unknown as { detail?: string; estado?: string };
}

export async function fetchChannelWebhookInfo(id: number): Promise<WebhookInfoResponse> {
  const { data, error } = await apiClient.GET("/api/channels/canales/{id}/webhook-info/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data as unknown as WebhookInfoResponse;
}

export async function fetchOutboundCaptures(params: {
  page?: number;
  page_size?: number;
  canal?: number | "";
  estado?: string;
  destinatario?: string;
} = {}) {
  const query = cleanParams({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    canal: params.canal,
    estado: params.estado,
    destinatario: params.destinatario?.trim(),
  });
  const { data, error } = await apiClient.GET("/api/channels/capturas/", {
    params: { query: query as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function fetchWebhookLogs(params: {
  page?: number;
  page_size?: number;
  canal?: number | "";
  proveedor?: string;
  firma_valida?: string;
} = {}) {
  const query = cleanParams({
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    canal: params.canal,
    proveedor: params.proveedor,
    firma_valida: params.firma_valida,
  });
  const { data, error } = await apiClient.GET("/api/channels/webhook-logs/", {
    params: { query: query as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function fetchDepartments() {
  const { data, error } = await apiClient.GET("/api/core/departamentos/", {
    params: { query: { page_size: 100 } },
  });
  if (error || !data) throw error;
  return data.results;
}

// ---------------------------------------------------------------------------
// Telegram Bot API Webhook Registration
// ---------------------------------------------------------------------------

export async function registerTelegramWebhook(id: number): Promise<TelegramWebhookRegisterResponse> {
  const { data, error } = await apiClient.POST("/api/channels/canales/{id}/registrar-webhook/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

// ---------------------------------------------------------------------------
// Email Accounts (IMAP/SMTP, Gmail OAuth, Microsoft Graph)
// ---------------------------------------------------------------------------

export async function fetchEmailAccounts(params: {
  page?: number;
  page_size?: number;
  proveedor?: string;
  estado?: string;
  search?: string;
} = {}) {
  const query = cleanParams({
    page: params.page ?? 1,
    page_size: params.page_size ?? 50,
    proveedor: params.proveedor,
    estado: params.estado,
    search: params.search?.trim(),
  });
  const { data, error } = await apiClient.GET("/api/channels/correo/cuentas/", {
    params: { query: query as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function createEmailAccount(body: EmailAccountRequest): Promise<EmailAccount> {
  const { data, error } = await apiClient.POST("/api/channels/correo/cuentas/", {
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function updateEmailAccount(
  id: number,
  body: PatchedEmailAccountRequest,
): Promise<EmailAccount> {
  const { data, error } = await apiClient.PATCH("/api/channels/correo/cuentas/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteEmailAccount(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/channels/correo/cuentas/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

export async function testEmailAccount(id: number): Promise<ChannelTestResponse> {
  const { data, error } = await apiClient.POST("/api/channels/correo/cuentas/{id}/probar/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function syncEmailAccountApi(id: number): Promise<EmailSyncResponse> {
  const { data, error } = await apiClient.POST("/api/channels/correo/cuentas/{id}/sincronizar/", {
    params: { path: { id } },
  });
  if (error || !data) throw error;
  return data;
}

export async function startEmailOAuth(
  id: number,
  redirectUri?: string,
): Promise<EmailOAuthStartResponse> {
  const { data, error } = await apiClient.POST("/api/channels/correo/cuentas/{id}/oauth/iniciar/", {
    params: { path: { id } },
    body: { redirect_uri: redirectUri || "" },
  });
  if (error || !data) throw error;
  return data;
}

export async function completeEmailOAuth(
  id: number,
  body: { code: string; state: string; redirect_uri?: string },
): Promise<EmailOAuthCallbackResponse> {
  const { data, error } = await apiClient.POST(
    "/api/channels/correo/cuentas/{id}/oauth/callback/",
    {
      params: { path: { id } },
      body: {
        code: body.code,
        state: body.state,
        redirect_uri: body.redirect_uri || "",
      },
    },
  );
  if (error || !data) throw error;
  return data;
}

// ---------------------------------------------------------------------------
// Email Templates (Variables {{nombre}} & Firma por área)
// ---------------------------------------------------------------------------

export async function fetchEmailTemplates(params: {
  page?: number;
  page_size?: number;
  departamento?: number | "";
  activo?: "true" | "false" | "";
  search?: string;
} = {}) {
  const query = cleanParams({
    page: params.page ?? 1,
    page_size: params.page_size ?? 50,
    departamento: params.departamento,
    activo: params.activo,
    search: params.search?.trim(),
  });
  const { data, error } = await apiClient.GET("/api/channels/correo/plantillas/", {
    params: { query: query as { page?: number; page_size?: number } },
  });
  if (error || !data) throw error;
  return data;
}

export async function createEmailTemplate(body: EmailTemplateRequest): Promise<EmailTemplate> {
  const { data, error } = await apiClient.POST("/api/channels/correo/plantillas/", {
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function updateEmailTemplate(
  id: number,
  body: PatchedEmailTemplateRequest,
): Promise<EmailTemplate> {
  const { data, error } = await apiClient.PATCH("/api/channels/correo/plantillas/{id}/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}

export async function deleteEmailTemplate(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/channels/correo/plantillas/{id}/", {
    params: { path: { id } },
  });
  if (error) throw error;
}

export async function renderEmailTemplateApi(
  id: number,
  body: { conversacion_id?: number | null; variables?: Record<string, string> },
): Promise<EmailTemplateRenderResponse> {
  const { data, error } = await apiClient.POST("/api/channels/correo/plantillas/{id}/render/", {
    params: { path: { id } },
    body,
  });
  if (error || !data) throw error;
  return data;
}
