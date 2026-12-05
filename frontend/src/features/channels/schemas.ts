import { z } from "zod";

const dayScheduleSchema = z.object({
  cerrado: z.boolean(),
  inicio: z.string(),
  fin: z.string(),
});

export const channelFormSchema = z.object({
  nombre: z.string().trim().min(2, "El nombre del canal es obligatorio (mínimo 2 caracteres).").max(120),
  tipo: z.enum(["whatsapp_cloud", "whatsapp_qr", "instagram", "messenger", "webchat", "telegram", "email"]),
  activo: z.boolean(),
  departamento_default: z.number().nullable(),
  external_id: z.string().trim().max(160).optional().or(z.literal("")),
  waba_id: z.string().trim().max(120).optional().or(z.literal("")),
  numero_telefono: z.string().trim().max(40).optional().or(z.literal("")),
  nombre_cuenta: z.string().trim().max(120).optional().or(z.literal("")),
  api_base_url: z
    .string()
    .trim()
    .refine((v) => !v || /^https?:\/\/.+/.test(v), "Debe ser una URL válida (http:// o https://).")
    .optional()
    .or(z.literal("")),
  access_token: z.string().trim().optional().or(z.literal("")),
  app_secret: z.string().trim().optional().or(z.literal("")),
  verify_token: z.string().trim().optional().or(z.literal("")),
  mensaje_bienvenida: z.string().optional().or(z.literal("")),
  mensaje_fuera_horario: z.string().optional().or(z.literal("")),
  horario_atencion: z.object({
    activo: z.boolean(),
    zona_horaria: z.string().trim().min(1, "La zona horaria es obligatoria."),
    dias: z.object({
      mon: dayScheduleSchema,
      tue: dayScheduleSchema,
      wed: dayScheduleSchema,
      thu: dayScheduleSchema,
      fri: dayScheduleSchema,
      sat: dayScheduleSchema,
      sun: dayScheduleSchema,
    }),
  }),
});

export type ChannelFormValues = z.infer<typeof channelFormSchema>;

export const emailAccountFormSchema = z.object({
  nombre_canal: z.string().trim().min(2, "El nombre visible es obligatorio.").max(120),
  departamento_default: z.number().nullable(),
  proveedor: z.enum(["imap_smtp", "gmail", "graph"]),
  direccion_correo: z.string().trim().email("Ingresa una dirección de correo válida."),
  nombre_remitente: z.string().trim().max(160).optional().or(z.literal("")),
  imap_host: z.string().trim().max(255).optional().or(z.literal("")),
  imap_port: z.number().int().min(1).max(65535),
  imap_use_ssl: z.boolean(),
  smtp_host: z.string().trim().max(255).optional().or(z.literal("")),
  smtp_port: z.number().int().min(1).max(65535),
  smtp_use_tls: z.boolean(),
  smtp_use_ssl: z.boolean(),
  usuario: z.string().trim().max(255).optional().or(z.literal("")),
  password: z.string().optional().or(z.literal("")),
  oauth_client_id: z.string().trim().max(255).optional().or(z.literal("")),
  oauth_client_secret: z.string().optional().or(z.literal("")),
  oauth_scopes: z.string().trim().max(500).optional().or(z.literal("")),
  oauth_tenant_id: z.string().trim().max(120).optional().or(z.literal("")),
  carpeta: z.string().trim().min(1, "Indica la carpeta a sincronizar.").max(120),
  limite_diario: z.number().int().min(1, "El límite diario debe ser al menos 1.").max(100000),
  firma_texto: z.string().optional().or(z.literal("")),
  firma_html: z.string().optional().or(z.literal("")),
  activo: z.boolean(),
});

export type EmailAccountFormValues = z.infer<typeof emailAccountFormSchema>;

export const emailTemplateFormSchema = z.object({
  nombre: z.string().trim().min(2, "El nombre de la plantilla es obligatorio.").max(120),
  asunto: z.string().trim().min(2, "El asunto es obligatorio.").max(200),
  cuerpo_texto: z.string().trim().min(1, "El cuerpo de texto es obligatorio."),
  cuerpo_html: z.string().optional().or(z.literal("")),
  firma_area: z.string().optional().or(z.literal("")),
  departamento: z.number().nullable(),
  activo: z.boolean(),
});

export type EmailTemplateFormValues = z.infer<typeof emailTemplateFormSchema>;
