import { z } from "zod";

export const pauseBotSchema = z.object({
  modo: z.enum(["temporal", "indefinido"]),
  minutos: z.number().int().min(1, "Mínimo 1 minuto.").max(43200, "Máximo 30 días (43200 min).").nullable(),
  motivo: z.string().trim().max(240, "Máximo 240 caracteres.").optional().or(z.literal("")),
});

export type PauseBotFormValues = z.infer<typeof pauseBotSchema>;

export const internalNoteSchema = z.object({
  contenido: z.string().trim().min(1, "Escribe una nota interna antes de guardar."),
});

export type InternalNoteFormValues = z.infer<typeof internalNoteSchema>;

export const quickReplySchema = z.object({
  atajo: z
    .string()
    .trim()
    .min(1, "El atajo es obligatorio.")
    .max(50, "Máximo 50 caracteres.")
    .transform((v) => v.replace(/^\/+/, "").toLowerCase()),
  titulo: z.string().trim().min(2, "El título es obligatorio.").max(120),
  contenido: z.string().trim().min(1, "El contenido de la respuesta es obligatorio."),
  categoria: z.string().trim().max(60).optional().or(z.literal("")),
  departamento: z.number().nullable(),
  activo: z.boolean(),
});

export type QuickReplyFormValues = z.infer<typeof quickReplySchema>;

export const newConversationSchema = z.object({
  canal: z.number().int().positive("Selecciona un canal."),
  contacto_external_id: z.string().trim().min(1, "El identificador externo / teléfono es obligatorio.").max(160),
  contacto_nombre: z.string().trim().max(160).optional().or(z.literal("")),
  contacto_telefono: z.string().trim().max(40).optional().or(z.literal("")),
  asunto: z.string().trim().max(200).optional().or(z.literal("")),
  departamento: z.number().nullable(),
  prioridad: z.enum(["baja", "normal", "alta", "urgente"]),
});

export type NewConversationFormValues = z.infer<typeof newConversationSchema>;

export const templateMessageSchema = z.object({
  template_name: z.string().trim().min(1, "Indica el nombre de la plantilla aprobada en Meta."),
  language_code: z.string().trim().min(2, "Código de idioma requerido (ej. es, es_MX)."),
  contenido: z.string().trim().optional().or(z.literal("")),
  pausar_bot: z.boolean(),
});

export type TemplateMessageFormValues = z.infer<typeof templateMessageSchema>;
