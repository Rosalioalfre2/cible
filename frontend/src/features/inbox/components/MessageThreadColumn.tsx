"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Alert,
  Autocomplete,
  Avatar,
  Box,
  Button,
  Checkbox,
  Chip,
  CircularProgress,
  Divider,
  FormControlLabel,
  IconButton,
  List,
  ListItemButton,
  ListItemText,
  Paper,
  Skeleton,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  AlertCircle,
  ArrowLeft,
  Bot,
  BotOff,
  Check,
  CheckCheck,
  CheckCircle2,
  Clock,
  FileText,
  Info,
  Paperclip,
  Play,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  X,
  Zap,
} from "lucide-react";
import { ChannelIcon } from "@/features/channels/components/ChannelIcon";
import { EmailMessageMeta } from "@/features/channels/components/EmailMessageMeta";
import { EmailReplyToolbar } from "@/features/channels/components/EmailReplyToolbar";
import { formatDateTime, formatDayLabel, formatTime } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import { resumirConversacion, sugerirRespuestas } from "@/features/ia/copilotoApi";
import { useAuthStore } from "@/store/useAuthStore";
import { PERMISOS } from "@/utils/permisos";
import {
  reopenConversation,
  fetchApprovedTemplates,
  renderQuickReply,
  resolveConversation,
  resumeConversationBot,
  sendConversationMessage,
} from "../api";
import { templateMessageSchema, type TemplateMessageFormValues } from "../schemas";
import {
  ESTADO_META,
  SLA_ESTADO_META,
  computeLiveWindowRemaining,
  formatRemainingDuration,
  parseSlaEstado,
  parseVentana24h,
  type Conversation,
  type Message,
  type QuickReply,
  type SendMessageTipo,
} from "../types";

interface MessageThreadColumnProps {
  conversation: Conversation | null;
  messages: Message[];
  loadingMessages: boolean;
  quickReplies: QuickReply[];
  canRespond: boolean;
  composerText: string;
  onComposerTextChange: (value: string) => void;
  onOpenPauseBot: () => void;
  onOpenQuickReplies: () => void;
  onConversationUpdated: (conv: Conversation) => void;
  onMessageSent: () => void;
  onBackMobile?: () => void;
  onToggleInfoPanel?: () => void;
  infoPanelOpen?: boolean;
}

function inferTipoFromFile(file: File): SendMessageTipo {
  if (file.type.startsWith("image/")) return "image";
  if (file.type.startsWith("audio/")) return "audio";
  if (file.type.startsWith("video/")) return "video";
  return "document";
}

function DeliveryStatusIcon({ estado, error }: { estado: Message["estado_entrega"]; error?: string }) {
  switch (estado) {
    case "leido":
      return (
        <Tooltip title="Leído">
          <Box component="span" sx={{ color: "#38bdf8", display: "inline-flex" }}>
            <CheckCheck size={14} />
          </Box>
        </Tooltip>
      );
    case "entregado":
      return (
        <Tooltip title="Entregado">
          <Box component="span" sx={{ opacity: 0.8, display: "inline-flex" }}>
            <CheckCheck size={14} />
          </Box>
        </Tooltip>
      );
    case "enviado":
      return (
        <Tooltip title="Enviado">
          <Box component="span" sx={{ opacity: 0.75, display: "inline-flex" }}>
            <Check size={14} />
          </Box>
        </Tooltip>
      );
    case "capturado":
      return (
        <Tooltip title="Capturado en modo seguro (OUTBOUND_MODE=captura)">
          <Box component="span" sx={{ color: "info.main", display: "inline-flex" }}>
            <ShieldCheck size={14} />
          </Box>
        </Tooltip>
      );
    case "fallido":
      return (
        <Tooltip title={error || "Error al enviar el mensaje"}>
          <Box component="span" sx={{ color: "error.main", display: "inline-flex" }}>
            <AlertCircle size={14} />
          </Box>
        </Tooltip>
      );
    case "pendiente":
      return (
        <Tooltip title="Pendiente">
          <Box component="span" sx={{ opacity: 0.65, display: "inline-flex" }}>
            <Clock size={13} />
          </Box>
        </Tooltip>
      );
    default:
      return null;
  }
}

export function MessageThreadColumn({
  conversation,
  messages,
  loadingMessages,
  quickReplies,
  canRespond,
  composerText,
  onComposerTextChange,
  onOpenPauseBot,
  onOpenQuickReplies,
  onConversationUpdated,
  onMessageSent,
  onBackMobile,
  onToggleInfoPanel,
  infoPanelOpen,
}: MessageThreadColumnProps) {
  const [attachment, setAttachment] = useState<File | null>(null);
  const puedeCopiloto = useAuthStore((st) => st.hasPermission)(PERMISOS.ia.copiloto.usar);
  // Se guardan con el id de la conversación para ocultarlos al cambiar de conversación.
  const [sugState, setSugState] = useState<{ id: number; lista: string[] } | null>(null);
  const [resState, setResState] = useState<{ id: number; texto: string } | null>(null);
  const sugerencias = conversation && sugState?.id === conversation.id ? sugState!.lista : [];
  const resumen = conversation && resState?.id === conversation.id ? resState!.texto : null;
  const setSugerencias = (f: string[] | ((l: string[]) => string[])) =>
    setSugState((p) => ({ id: conversation!.id, lista: typeof f === "function" ? f(p?.id === conversation?.id ? p!.lista : []) : f }));
  const [pausarBotOnSend, setPausarBotOnSend] = useState(false);
  const [templateMode, setTemplateMode] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [renderingReplyId, setRenderingReplyId] = useState<number | null>(null);
  const [emailDraft, setEmailDraft] = useState<{
    convId: number | null;
    subject: string;
    cc: string;
    bcc: string;
    templateId: number | null;
  }>({ convId: null, subject: "", cc: "", bcc: "", templateId: null });

  const isEmailChannel = conversation?.canal_tipo === "email";
  const defaultEmailSubject = conversation?.asunto
    ? /^re:/i.test(conversation.asunto)
      ? conversation.asunto
      : `Re: ${conversation.asunto}`
    : "";
  const activeEmailSubject =
    emailDraft.convId === conversation?.id ? emailDraft.subject : defaultEmailSubject;
  const activeEmailCc = emailDraft.convId === conversation?.id ? emailDraft.cc : "";
  const activeEmailBcc = emailDraft.convId === conversation?.id ? emailDraft.bcc : "";
  const activeEmailTemplateId =
    emailDraft.convId === conversation?.id ? emailDraft.templateId : null;

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Tick live countdown every 30s
  useEffect(() => {
    const interval = setInterval(() => setNowMs(Date.now()), 30_000);
    return () => clearInterval(interval);
  }, []);

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, conversation?.id]);

  const templateForm = useForm<TemplateMessageFormValues>({
    resolver: zodResolver(templateMessageSchema),
    defaultValues: {
      template_name: "",
      language_code: "es",
      contenido: "",
      pausar_bot: false,
    },
  });

  const ventana = useMemo(
    () => parseVentana24h(conversation?.ventana_24h),
    [conversation?.ventana_24h],
  );
  const sla = useMemo(
    () => parseSlaEstado(conversation?.sla_estado),
    [conversation?.sla_estado],
  );

  const approvedTemplates = useQuery({
    queryKey: ["inbox", "plantillas-aprobadas", conversation?.canal],
    queryFn: () => fetchApprovedTemplates(conversation!.canal),
    enabled: Boolean(conversation) && ventana.aplica_ventana,
  });

  const liveSecondsLeft = computeLiveWindowRemaining(ventana, nowMs);
  const windowExpired = ventana.aplica_ventana && (!ventana.abierta || liveSecondsLeft <= 0);
  const windowExpiringSoon = ventana.aplica_ventana && !windowExpired && liveSecondsLeft < 7200;

  // Inline /slash quick reply filter
  const slashMatch = composerText.startsWith("/") ? composerText.slice(1).toLowerCase() : null;
  const matchingQuickReplies = useMemo(() => {
    if (slashMatch === null) return [];
    return quickReplies
      .filter((qr) => qr.activo !== false)
      .filter(
        (qr) =>
          qr.atajo.toLowerCase().includes(slashMatch) ||
          qr.titulo.toLowerCase().includes(slashMatch),
      )
      .slice(0, 6);
  }, [quickReplies, slashMatch]);

  const sugerirMutation = useMutation({
    mutationFn: () => sugerirRespuestas(conversation!.id),
    onSuccess: (r) => setSugerencias(r.sugerencias),
    onError: (err) => notifyError(err, "No se pudieron generar sugerencias."),
  });

  const resumirMutation = useMutation({
    mutationFn: () => resumirConversacion(conversation!.id),
    onSuccess: (r) => {
      setResState({ id: conversation!.id, texto: r.texto });
      notifySuccess("Resumen guardado en el contacto.");
    },
    onError: (err) => notifyError(err, "No se pudo generar el resumen."),
  });

  const sendMutation = useMutation({
    mutationFn: async () => {
      if (!conversation) throw new Error("Sin conversación");
      const tipo: SendMessageTipo = attachment ? inferTipoFromFile(attachment) : "text";
      const emailMetadata: Record<string, unknown> = {};
      if (conversation.canal_tipo === "email") {
        if (activeEmailSubject.trim()) emailMetadata.subject = activeEmailSubject.trim();
        const ccList = activeEmailCc
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
        const bccList = activeEmailBcc
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
        if (ccList.length > 0) emailMetadata.cc = ccList;
        if (bccList.length > 0) emailMetadata.bcc = bccList;
        if (activeEmailTemplateId) emailMetadata.template_id = activeEmailTemplateId;
      }
      return sendConversationMessage(conversation.id, {
        tipo,
        contenido: composerText.trim(),
        archivo: attachment,
        metadata: Object.keys(emailMetadata).length > 0 ? emailMetadata : undefined,
        pausar_bot: pausarBotOnSend,
      });
    },
    onSuccess: () => {
      onComposerTextChange("");
      setAttachment(null);
      if (conversation?.canal_tipo === "email") {
        setEmailDraft({
          convId: conversation.id,
          subject: defaultEmailSubject,
          cc: "",
          bcc: "",
          templateId: null,
        });
      }
      onMessageSent();
    },
    onError: (err) => notifyError(err, "No se pudo enviar el mensaje."),
  });

  const sendTemplateMutation = useMutation({
    mutationFn: async (values: TemplateMessageFormValues) => {
      if (!conversation) throw new Error("Sin conversación");
      return sendConversationMessage(conversation.id, {
        tipo: "template",
        contenido: values.contenido || `[Plantilla: ${values.template_name}]`,
        metadata: {
          template_name: values.template_name,
          language_code: values.language_code,
        },
        pausar_bot: values.pausar_bot,
      });
    },
    onSuccess: () => {
      notifySuccess("Plantilla enviada correctamente.");
      templateForm.reset({ template_name: "", language_code: "es", contenido: "", pausar_bot: false });
      setTemplateMode(false);
      onMessageSent();
    },
    onError: (err) => notifyError(err, "No se pudo enviar la plantilla Meta."),
  });

  const resumeBotMutation = useMutation({
    mutationFn: () => resumeConversationBot(conversation!.id),
    onSuccess: (updated) => {
      notifySuccess("Bot reanudado en esta conversación.");
      onConversationUpdated(updated);
    },
    onError: (err) => notifyError(err, "No se pudo reanudar el bot."),
  });

  const resolveMutation = useMutation({
    mutationFn: () => resolveConversation(conversation!.id),
    onSuccess: (updated) => {
      notifySuccess("Conversación marcada como resuelta.");
      onConversationUpdated(updated);
    },
    onError: (err) => notifyError(err, "No se pudo resolver la conversación."),
  });

  const reopenMutation = useMutation({
    mutationFn: () => reopenConversation(conversation!.id),
    onSuccess: (updated) => {
      notifySuccess("Conversación reabierta.");
      onConversationUpdated(updated);
    },
    onError: (err) => notifyError(err, "No se pudo reabrir la conversación."),
  });

  const handleApplyQuickReply = async (qr: QuickReply) => {
    if (!conversation) return;
    setRenderingReplyId(qr.id);
    try {
      const rendered = await renderQuickReply(qr.id, conversation.id);
      onComposerTextChange(rendered.contenido_renderizado);
    } catch (err) {
      notifyError(err, "No se pudo insertar la respuesta rápida.");
    } finally {
      setRenderingReplyId(null);
    }
  };

  // Expose insertion when triggered from parent modal via custom window event or callback?
  // Handled cleanly through direct quick reply button below.

  if (!conversation) {
    return (
      <Box
        sx={{
          flex: 1,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          p: 4,
          textAlign: "center",
          bgcolor: "background.default",
        }}
      >
        <Typography variant="h6" sx={{ fontWeight: 750, mb: 0.75 }}>
          Selecciona una conversación
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ maxWidth: 420 }}>
          Elige un hilo en la columna izquierda para ver el historial de mensajes, gestionar la ventana de 24 horas,
          pausar el bot o colaborar con notas internas.
        </Typography>
      </Box>
    );
  }

  const displayName =
    conversation.contacto_nombre || conversation.contacto_telefono || conversation.contacto_external_id;
  const estadoMeta = ESTADO_META[conversation.estado ?? "abierta"];
  const slaMeta = SLA_ESTADO_META[sla.estado];
  const isResolved = conversation.estado === "resuelta" || conversation.estado === "cerrada";
  const showTemplateComposer = templateMode || windowExpired;

  return (
    <Box
      sx={{
        flex: 1,
        display: "flex",
        flexDirection: "column",
        height: "100%",
        minWidth: 0,
        bgcolor: "background.default",
      }}
    >
      {/* Header */}
      <Box
        sx={{
          px: 2,
          py: 1.25,
          bgcolor: "background.paper",
          borderBottom: 1,
          borderColor: "divider",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 1.5,
          flexWrap: "wrap",
        }}
      >
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, minWidth: 0 }}>
          {onBackMobile && (
            <IconButton size="small" onClick={onBackMobile} sx={{ display: { lg: "none" } }}>
              <ArrowLeft size={18} />
            </IconButton>
          )}
          <Avatar
            src={conversation.contacto_avatar_url || undefined}
            sx={{ width: 38, height: 38, bgcolor: "primary.main", fontSize: 13, fontWeight: 700 }}
          >
            {displayName.slice(0, 2).toUpperCase()}
          </Avatar>
          <Box sx={{ minWidth: 0 }}>
            <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap" }}>
              <Typography variant="subtitle1" noWrap sx={{ fontWeight: 750 }}>
                {displayName}
              </Typography>
              <Chip size="small" color={estadoMeta.color} label={estadoMeta.label} sx={{ height: 20, fontSize: 11 }} />
              {sla.tiene_sla && (
                <Tooltip
                  title={
                    sla.primera_respuesta_vence_en
                      ? `1ra resp: ${formatDateTime(sla.primera_respuesta_vence_en)} | Resol: ${formatDateTime(sla.resolucion_vence_en)}`
                      : ""
                  }
                >
                  <Chip size="small" variant="outlined" color={slaMeta.color} label={slaMeta.label} sx={{ height: 20, fontSize: 11 }} />
                </Tooltip>
              )}
            </Box>
            <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, color: "text.secondary" }}>
              <ChannelIcon tipo={conversation.canal_tipo} size={13} />
              <Typography variant="caption" noWrap>
                {conversation.canal_nombre} · {conversation.contacto_telefono || conversation.contacto_external_id}
              </Typography>
            </Box>
          </Box>
        </Box>

        <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap" }}>
          {canRespond && (
            conversation.bot_pausado_activo ? (
              <Button
                size="small"
                variant="outlined"
                color="success"
                startIcon={resumeBotMutation.isPending ? <CircularProgress size={13} /> : <Play size={14} />}
                disabled={resumeBotMutation.isPending}
                onClick={() => resumeBotMutation.mutate()}
              >
                Reanudar bot
              </Button>
            ) : (
              <Button
                size="small"
                variant="outlined"
                color="warning"
                startIcon={<BotOff size={14} />}
                onClick={onOpenPauseBot}
              >
                Pausar bot
              </Button>
            )
          )}

          {canRespond && (
            isResolved ? (
              <Button
                size="small"
                variant="outlined"
                startIcon={reopenMutation.isPending ? <CircularProgress size={13} /> : <RotateCcw size={14} />}
                disabled={reopenMutation.isPending}
                onClick={() => reopenMutation.mutate()}
              >
                Reabrir
              </Button>
            ) : (
              <Button
                size="small"
                variant="contained"
                color="success"
                startIcon={resolveMutation.isPending ? <CircularProgress size={13} color="inherit" /> : <CheckCircle2 size={14} />}
                disabled={resolveMutation.isPending}
                onClick={() => resolveMutation.mutate()}
              >
                Resolver
              </Button>
            )
          )}

          {onToggleInfoPanel && (
            <Tooltip title={infoPanelOpen ? "Ocultar panel de contacto y notas" : "Mostrar panel de contacto y notas"}>
              <IconButton size="small" color={infoPanelOpen ? "primary" : "default"} onClick={onToggleInfoPanel}>
                <Info size={18} />
              </IconButton>
            </Tooltip>
          )}
        </Box>
      </Box>

      {/* Ventana 24h Banner (always visible) */}
      <Box
        sx={{
          px: 2,
          py: 0.85,
          borderBottom: 1,
          borderColor: "divider",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: 1,
          bgcolor: windowExpired
            ? "error.main"
            : windowExpiringSoon
              ? "warning.main"
              : ventana.aplica_ventana
                ? "success.main"
                : "background.paper",
          color: ventana.aplica_ventana ? "#fff" : "text.secondary",
        }}
      >
        <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          <Clock size={15} />
          {ventana.aplica_ventana ? (
            windowExpired ? (
              <Typography variant="caption" sx={{ fontWeight: 700 }}>
                Ventana 24h de WhatsApp Cloud expirada
                {ventana.expira_en ? ` (venció el ${formatDateTime(ventana.expira_en)})` : ""}. Solo puedes
                enviar plantillas aprobadas por Meta.
              </Typography>
            ) : (
              <Typography variant="caption" sx={{ fontWeight: 700 }}>
                Ventana 24h abierta · {formatRemainingDuration(liveSecondsLeft)} restantes
                {ventana.expira_en ? ` (vence ${formatDateTime(ventana.expira_en)})` : ""}
              </Typography>
            )
          ) : (
            <Typography variant="caption">
              Ventana de atención: sin restricción de 24h en este canal ({conversation.canal_tipo}).
            </Typography>
          )}
        </Box>

        {ventana.aplica_ventana && canRespond && !windowExpired && (
          <Button
            size="small"
            variant="outlined"
            onClick={() => setTemplateMode((v) => !v)}
            sx={{
              color: "#fff",
              borderColor: "rgba(255,255,255,0.6)",
              py: 0.15,
              fontSize: 11,
              "&:hover": { borderColor: "#fff", bgcolor: "rgba(255,255,255,0.12)" },
            }}
          >
            {templateMode ? "Volver a mensaje libre" : "Enviar plantilla Meta"}
          </Button>
        )}
      </Box>

      {/* Bot Paused Banner */}
      {conversation.bot_pausado_activo && (
        <Alert
          severity="warning"
          icon={<BotOff size={17} />}
          sx={{ borderRadius: 0, py: 0.4 }}
          action={
            canRespond && (
              <Button
                color="inherit"
                size="small"
                disabled={resumeBotMutation.isPending}
                onClick={() => resumeBotMutation.mutate()}
              >
                Reanudar
              </Button>
            )
          }
        >
          <Typography variant="caption" sx={{ fontWeight: 600 }}>
            Bot pausado{" "}
            {conversation.bot_pausado_hasta
              ? `hasta ${formatDateTime(conversation.bot_pausado_hasta)}`
              : "indefinidamente"}
            {conversation.bot_pausado_motivo ? ` — ${conversation.bot_pausado_motivo}` : ""}
          </Typography>
        </Alert>
      )}

      {/* Messages Thread */}
      <Box
        sx={{
          flex: 1,
          overflowY: "auto",
          px: { xs: 1.5, sm: 2.5 },
          py: 2,
          display: "flex",
          flexDirection: "column",
          bgcolor: (theme) => (theme.palette.mode === "dark" ? "rgba(255,255,255,0.03)" : "rgba(0,0,0,0.035)"),
        }}
      >
        {loadingMessages ? (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
            <Skeleton variant="rounded" width="55%" height={54} />
            <Skeleton variant="rounded" width="48%" height={60} sx={{ alignSelf: "flex-end" }} />
            <Skeleton variant="rounded" width="60%" height={48} />
            <Skeleton variant="rounded" width="40%" height={52} sx={{ alignSelf: "flex-end" }} />
          </Box>
        ) : messages.length === 0 ? (
          <Box sx={{ my: "auto", textAlign: "center", py: 6 }}>
            <Typography variant="body2" color="text.secondary">
              Esta conversación aún no tiene mensajes. Envía el primer mensaje abajo.
            </Typography>
          </Box>
        ) : (
          messages.map((msg, idx) => {
            const prev = idx > 0 ? messages[idx - 1] : null;
            const next = idx < messages.length - 1 ? messages[idx + 1] : null;
            const dayKey = (m: typeof msg | null) => (m ? new Date(m.creado_en).toDateString() : "");
            const newDay = dayKey(prev) !== dayKey(msg);
            const daySeparator = newDay ? (
              <Box sx={{ display: "flex", justifyContent: "center", my: 1.5 }}>
                <Chip
                  size="small"
                  label={formatDayLabel(msg.creado_en)}
                  sx={{ bgcolor: "action.selected", fontSize: 11.5, fontWeight: 600, height: 22 }}
                />
              </Box>
            ) : null;

            if (msg.direccion === "sistema" || msg.tipo === "system") {
              return (
                <Box key={msg.id}>
                  {daySeparator}
                  <Box sx={{ display: "flex", justifyContent: "center", my: 0.5 }}>
                    <Chip
                      size="small"
                      variant="outlined"
                      label={`${msg.contenido} · ${formatTime(msg.creado_en)}`}
                      sx={{ maxWidth: "90%", height: "auto", py: 0.4, "& .MuiChip-label": { whiteSpace: "normal", fontSize: 11.5 } }}
                    />
                  </Box>
                </Box>
              );
            }

            const isOutbound = msg.direccion === "saliente";
            const sameSender = (m: typeof msg | null) =>
              !!m && m.direccion === msg.direccion && m.direccion !== "sistema" && m.tipo !== "system";
            // Agrupa mensajes seguidos del mismo lado (estilo Telegram): solo el último lleva "cola".
            const groupedWithPrev = !newDay && sameSender(prev);
            const lastOfGroup =
              !sameSender(next) || new Date(next!.creado_en).toDateString() !== dayKey(msg);
            const mediaSrc = msg.archivo_url || msg.media_url || "";
            const meta = (msg.metadata && typeof msg.metadata === "object"
              ? msg.metadata
              : {}) as Record<string, unknown>;
            const hasMedia = !!mediaSrc && msg.tipo !== "text";
            const showHeader =
              !groupedWithPrev && (msg.es_bot || msg.tipo === "template" || msg.tipo === "comment" || isOutbound);

            const timeStamp = (
              <Box
                component="span"
                title={formatDateTime(msg.creado_en)}
                sx={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 0.4,
                  opacity: 0.7,
                  fontSize: 11,
                  lineHeight: 1,
                  whiteSpace: "nowrap",
                  ...(hasMedia
                    ? { float: "right", mt: 0.5 }
                    : { float: "right", ml: 1.25, mt: 1.1, mb: -0.25 }),
                }}
              >
                {formatTime(msg.creado_en)}
                {isOutbound && (
                  <DeliveryStatusIcon estado={msg.estado_entrega} error={msg.error_detalle} />
                )}
              </Box>
            );

            return (
              <Box key={msg.id}>
                {daySeparator}
                <Box
                  sx={{
                    display: "flex",
                    justifyContent: isOutbound ? "flex-end" : "flex-start",
                    mt: groupedWithPrev ? 0.25 : 1,
                  }}
                >
                  <Paper
                    elevation={0}
                    sx={{
                      maxWidth: { xs: "92%", sm: "78%", lg: "68%" },
                      minWidth: 84,
                      px: 1.25,
                      pt: 0.75,
                      pb: 0.6,
                      borderRadius: "14px",
                      // La esquina pegada al borde solo en el último mensaje del grupo, como una cola.
                      ...(lastOfGroup
                        ? isOutbound
                          ? { borderBottomRightRadius: "4px" }
                          : { borderBottomLeftRadius: "4px" }
                        : {}),
                      bgcolor: isOutbound ? "primary.main" : "background.paper",
                      color: isOutbound ? "primary.contrastText" : "text.primary",
                      boxShadow: "0 1px 1px rgba(0,0,0,0.12)",
                      overflow: "hidden",
                    }}
                  >
                    {showHeader && (
                      <Box sx={{ display: "flex", alignItems: "center", gap: 0.6, mb: 0.25, flexWrap: "wrap" }}>
                        {msg.es_bot && <Bot size={13} />}
                        <Typography variant="caption" sx={{ fontWeight: 700, fontSize: 12, opacity: 0.9 }}>
                          {msg.es_bot ? "Bot automático" : isOutbound ? msg.autor_nombre || "Equipo" : displayName}
                        </Typography>
                        {msg.tipo === "template" && (
                          <Chip
                            size="small"
                            label={`Plantilla${meta.template_name ? `: ${String(meta.template_name)}` : ""}`}
                            sx={{
                              height: 17,
                              fontSize: 10,
                              bgcolor: isOutbound ? "rgba(255,255,255,0.2)" : "action.selected",
                              color: "inherit",
                            }}
                          />
                        )}
                        {msg.tipo === "comment" && (
                          <Chip size="small" label="Comentario en red social" sx={{ height: 17, fontSize: 10 }} />
                        )}
                      </Box>
                    )}

                    {isEmailChannel && <EmailMessageMeta meta={meta} isOutbound={isOutbound} />}

                    {mediaSrc && msg.tipo === "image" && (
                      <Box
                        component="img"
                        src={mediaSrc}
                        alt="Imagen adjunta"
                        sx={{ maxWidth: "100%", maxHeight: 300, borderRadius: 1.25, mb: msg.contenido ? 0.75 : 0.25, display: "block" }}
                      />
                    )}
                    {mediaSrc && msg.tipo === "audio" && (
                      <Box component="audio" controls src={mediaSrc} sx={{ maxWidth: "100%", mb: 0.5 }} />
                    )}
                    {mediaSrc && msg.tipo === "video" && (
                      <Box component="video" controls src={mediaSrc} sx={{ maxWidth: "100%", maxHeight: 260, borderRadius: 1.25, mb: 0.5 }} />
                    )}
                    {mediaSrc && msg.tipo === "document" && (
                      <Button
                        component="a"
                        href={mediaSrc}
                        target="_blank"
                        rel="noopener noreferrer"
                        size="small"
                        variant="outlined"
                        startIcon={<FileText size={14} />}
                        sx={{
                          mb: 0.5,
                          color: "inherit",
                          borderColor: isOutbound ? "rgba(255,255,255,0.45)" : "divider",
                        }}
                      >
                        Ver documento adjunto
                      </Button>
                    )}

                    {/* Texto con la hora flotando a la derecha, en la misma línea cuando cabe. */}
                    {msg.contenido ? (
                      <Typography variant="body2" component="div" sx={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
                        {msg.contenido}
                        {timeStamp}
                      </Typography>
                    ) : (
                      timeStamp
                    )}
                    <Box sx={{ clear: "both" }} />

                    {msg.estado_entrega === "fallido" && msg.error_detalle && (
                      <Typography variant="caption" sx={{ display: "block", mt: 0.5, color: "#fecaca" }}>
                        Error: {msg.error_detalle}
                      </Typography>
                    )}
                  </Paper>
                </Box>
              </Box>
            );
          })
        )}
        <div ref={bottomRef} />
      </Box>

      {/* Composer */}
      <Box
        sx={{
          p: 1.5,
          bgcolor: "background.paper",
          borderTop: 1,
          borderColor: "divider",
          position: "relative",
        }}
      >
        {!canRespond ? (
          <Alert severity="info" sx={{ py: 0.5 }}>
            Tienes acceso de solo lectura en esta bandeja (se requiere <code>inbox:conversacion:responder</code>).
          </Alert>
        ) : showTemplateComposer ? (
          <Box
            component="form"
            onSubmit={templateForm.handleSubmit((v) => sendTemplateMutation.mutate(v))}
            sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}
          >
            <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 1 }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
                <Sparkles size={16} />
                <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                  Enviar Plantilla Meta aprobada
                </Typography>
              </Box>
              {!windowExpired && (
                <Button size="small" onClick={() => setTemplateMode(false)}>
                  Cancelar plantilla
                </Button>
              )}
            </Box>

            <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "2fr 1fr" }, gap: 1.25 }}>
              <Controller
                name="template_name"
                control={templateForm.control}
                render={({ field }) => (
                  <Autocomplete
                    freeSolo
                    size="small"
                    loading={approvedTemplates.isLoading}
                    options={approvedTemplates.data ?? []}
                    getOptionLabel={(o) => (typeof o === "string" ? o : `${o.nombre} (${o.idioma})`)}
                    inputValue={field.value}
                    onInputChange={(_, v) => field.onChange(v)}
                    onChange={(_, v) => {
                      if (v && typeof v !== "string") {
                        field.onChange(v.nombre);
                        templateForm.setValue("language_code", v.idioma);
                        if (!templateForm.getValues("contenido")) templateForm.setValue("contenido", v.cuerpo);
                      }
                    }}
                    renderInput={(params) => (
                      <TextField
                        {...params}
                        label="Plantilla aprobada"
                        placeholder="Elige una plantilla aprobada por Meta"
                        error={Boolean(templateForm.formState.errors.template_name)}
                        helperText={
                          templateForm.formState.errors.template_name?.message ??
                          (approvedTemplates.isError
                            ? "No se pudo cargar el catálogo de plantillas; escribe el nombre exacto."
                            : undefined)
                        }
                      />
                    )}
                  />
                )}
              />
              <Controller
                name="language_code"
                control={templateForm.control}
                render={({ field }) => (
                  <TextField
                    {...field}
                    size="small"
                    label="Idioma"
                    placeholder="es"
                    error={Boolean(templateForm.formState.errors.language_code)}
                    helperText={templateForm.formState.errors.language_code?.message}
                  />
                )}
              />
            </Box>

            <Controller
              name="contenido"
              control={templateForm.control}
              render={({ field }) => (
                <TextField
                  {...field}
                  size="small"
                  label="Texto resumen / vista previa en historial (opcional)"
                  placeholder="Hola, retomamos tu consulta..."
                  fullWidth
                />
              )}
            />

            <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 1 }}>
              <Controller
                name="pausar_bot"
                control={templateForm.control}
                render={({ field }) => (
                  <FormControlLabel
                    control={
                      <Checkbox
                        size="small"
                        checked={field.value}
                        onChange={(e) => field.onChange(e.target.checked)}
                      />
                    }
                    label={<Typography variant="caption">Pausar bot al enviar</Typography>}
                  />
                )}
              />
              <Button
                type="submit"
                variant="contained"
                size="small"
                disabled={sendTemplateMutation.isPending}
                startIcon={sendTemplateMutation.isPending ? <CircularProgress size={14} color="inherit" /> : <Send size={14} />}
              >
                Enviar plantilla
              </Button>
            </Box>
          </Box>
        ) : (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
            {/* Inline /slash Quick Replies Picker */}
            {matchingQuickReplies.length > 0 && (
              <Paper
                elevation={4}
                variant="outlined"
                sx={{
                  position: "absolute",
                  bottom: "100%",
                  left: 12,
                  right: 12,
                  mb: 0.75,
                  zIndex: 20,
                  maxHeight: 240,
                  overflowY: "auto",
                }}
              >
                <Box sx={{ px: 1.5, py: 0.75, bgcolor: "action.hover", display: "flex", alignItems: "center", gap: 0.75 }}>
                  <Zap size={13} />
                  <Typography variant="caption" sx={{ fontWeight: 700 }}>
                    Respuestas rápidas (haz clic para insertar)
                  </Typography>
                </Box>
                <Divider />
                <List dense disablePadding>
                  {matchingQuickReplies.map((qr) => (
                    <ListItemButton
                      key={qr.id}
                      disabled={renderingReplyId === qr.id}
                      onClick={() => handleApplyQuickReply(qr)}
                    >
                      <ListItemText
                        primary={
                          <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                            <Chip size="small" label={`/${qr.atajo}`} sx={{ height: 19, fontSize: 11, fontFamily: "monospace" }} />
                            <Typography variant="body2" sx={{ fontWeight: 600 }}>
                              {qr.titulo}
                            </Typography>
                          </Box>
                        }
                        secondary={
                          <Typography variant="caption" color="text.secondary" noWrap sx={{ display: "block" }}>
                            {qr.contenido}
                          </Typography>
                        }
                      />
                    </ListItemButton>
                  ))}
                </List>
              </Paper>
            )}

            {/* Email Reply Toolbar (Subject, CC, BCC, Templates) */}
            {isEmailChannel && (
              <EmailReplyToolbar
                conversationId={conversation.id}
                subject={activeEmailSubject}
                cc={activeEmailCc}
                bcc={activeEmailBcc}
                onSubjectChange={(value) =>
                  setEmailDraft({
                    convId: conversation.id,
                    subject: value,
                    cc: activeEmailCc,
                    bcc: activeEmailBcc,
                    templateId: activeEmailTemplateId,
                  })
                }
                onCcChange={(value) =>
                  setEmailDraft({
                    convId: conversation.id,
                    subject: activeEmailSubject,
                    cc: value,
                    bcc: activeEmailBcc,
                    templateId: activeEmailTemplateId,
                  })
                }
                onBccChange={(value) =>
                  setEmailDraft({
                    convId: conversation.id,
                    subject: activeEmailSubject,
                    cc: activeEmailCc,
                    bcc: value,
                    templateId: activeEmailTemplateId,
                  })
                }
                onTemplateApplied={({ templateId, subject, bodyText }) => {
                  setEmailDraft({
                    convId: conversation.id,
                    subject,
                    cc: activeEmailCc,
                    bcc: activeEmailBcc,
                    templateId,
                  });
                  onComposerTextChange(bodyText);
                }}
              />
            )}

            {/* Selected Attachment preview */}
            {attachment && (
              <Box
                sx={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  px: 1.25,
                  py: 0.6,
                  borderRadius: 1.5,
                  bgcolor: "action.hover",
                }}
              >
                <Box sx={{ display: "flex", alignItems: "center", gap: 1, minWidth: 0 }}>
                  <Paperclip size={14} />
                  <Typography variant="caption" noWrap>
                    {attachment.name} ({Math.max(1, Math.round(attachment.size / 1024))} KB)
                  </Typography>
                </Box>
                <IconButton size="small" onClick={() => setAttachment(null)}>
                  <X size={14} />
                </IconButton>
              </Box>
            )}

            {resumen && (
              <Alert severity="info" onClose={() => setResState(null)} sx={{ whiteSpace: "pre-wrap" }}>
                {resumen}
              </Alert>
            )}

            {sugerencias.length > 0 && (
              <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
                {sugerencias.map((t, i) => (
                  <Chip
                    key={i}
                    size="small"
                    variant="outlined"
                    color="primary"
                    label={t.length > 90 ? `${t.slice(0, 90)}…` : t}
                    title={t}
                    onClick={() => {
                      onComposerTextChange(t);
                      setSugerencias([]);
                    }}
                    onDelete={() => setSugerencias((l) => l.filter((_, j) => j !== i))}
                  />
                ))}
              </Box>
            )}

            <Box sx={{ display: "flex", gap: 1, alignItems: "flex-end" }}>
              <input
                ref={fileInputRef}
                type="file"
                hidden
                onChange={(e) => {
                  const file = e.target.files?.[0] ?? null;
                  setAttachment(file);
                  e.target.value = "";
                }}
              />

              <Tooltip title="Adjuntar imagen, audio, video o documento">
                <IconButton size="small" onClick={() => fileInputRef.current?.click()} sx={{ mb: 0.5 }}>
                  <Paperclip size={18} />
                </IconButton>
              </Tooltip>

              <Tooltip title="Insertar o gestionar respuestas rápidas (/atajo)">
                <IconButton size="small" onClick={onOpenQuickReplies} sx={{ mb: 0.5 }}>
                  <Zap size={18} />
                </IconButton>
              </Tooltip>

              {puedeCopiloto && (
                <>
                  <Tooltip title="Sugerir respuestas con IA">
                    <span>
                      <IconButton size="small" disabled={sugerirMutation.isPending} onClick={() => sugerirMutation.mutate()} sx={{ mb: 0.5 }}>
                        {sugerirMutation.isPending ? <CircularProgress size={16} /> : <Sparkles size={18} />}
                      </IconButton>
                    </span>
                  </Tooltip>
                  <Tooltip title="Resumir conversación (se guarda en el contacto)">
                    <span>
                      <IconButton size="small" disabled={resumirMutation.isPending} onClick={() => resumirMutation.mutate()} sx={{ mb: 0.5 }}>
                        {resumirMutation.isPending ? <CircularProgress size={16} /> : <FileText size={18} />}
                      </IconButton>
                    </span>
                  </Tooltip>
                </>
              )}

              <TextField
                multiline
                maxRows={4}
                fullWidth
                size="small"
                placeholder="Escribe un mensaje o /atajo para respuesta rápida... (Enter para enviar)"
                value={composerText}
                onChange={(e) => onComposerTextChange(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    if ((composerText.trim() || attachment) && !sendMutation.isPending) {
                      sendMutation.mutate();
                    }
                  }
                }}
              />

              <Button
                variant="contained"
                disabled={sendMutation.isPending || (!composerText.trim() && !attachment)}
                onClick={() => sendMutation.mutate()}
                sx={{ minWidth: 44, height: 40, px: 1.75 }}
              >
                {sendMutation.isPending ? <CircularProgress size={16} color="inherit" /> : <Send size={16} />}
              </Button>
            </Box>

            <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 1 }}>
              <FormControlLabel
                control={
                  <Checkbox
                    size="small"
                    checked={pausarBotOnSend}
                    onChange={(e) => setPausarBotOnSend(e.target.checked)}
                  />
                }
                label={<Typography variant="caption" color="text.secondary">Pausar bot automáticamente al enviar</Typography>}
              />
              <Typography variant="caption" color="text.secondary">
                Tip: escribe <code>/</code> para buscar respuestas rápidas
              </Typography>
            </Box>
          </Box>
        )}
      </Box>
    </Box>
  );
}
