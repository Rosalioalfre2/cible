"use client";

import { useMemo, useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Alert,
  Avatar,
  Badge,
  Box,
  Button,
  Chip,
  CircularProgress,
  Divider,
  FormControl,
  IconButton,
  InputLabel,
  List,
  ListItemButton,
  ListItemText,
  MenuItem,
  Paper,
  Select,
  Skeleton,
  Tab,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  AtSign,
  Bot,
  BotOff,
  Clock,
  Plus,
  Send,
  ShieldCheck,
  Sparkles,
  StickyNote,
  Tag,
  User,
  UserCheck,
} from "lucide-react";
import { ChannelIcon } from "@/features/channels/components/ChannelIcon";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDateTime } from "@/utils/format";
import { notifyError, notifySuccess } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import {
  assignConversation,
  createInternalNote,
  fetchContact360,
  patchConversation,
} from "../api";
import { internalNoteSchema, type InternalNoteFormValues } from "../schemas";
import {
  ESTADO_META,
  PRIORIDAD_META,
  SLA_ESTADO_META,
  formatRemainingDuration,
  parseMentions,
  parseSlaEstado,
  parseTags,
  parseVentana24h,
  type Conversation,
  type ConversationEstado,
  type ConversationPrioridad,
  type DepartmentItem,
  type InternalNote,
  type UserItem,
} from "../types";

interface ContactAndNotesColumnProps {
  conversation: Conversation | null;
  notes: InternalNote[];
  loadingNotes: boolean;
  users: UserItem[];
  departments: DepartmentItem[];
  canRespond: boolean;
  canAssign: boolean;
  onConversationUpdated: (conv: Conversation) => void;
  onNoteCreated: () => void;
  onOpenPauseBot: () => void;
}

function renderHighlightedNote(content: string) {
  const parts = content.split(/(@[A-Za-z0-9._%+-]+(?:@[A-Za-z0-9.-]+\.[A-Za-z]{2,})?)/g);
  return parts.map((part, idx) =>
    part.startsWith("@") && part.length > 1 ? (
      <Box
        key={idx}
        component="span"
        sx={{
          bgcolor: "primary.main",
          color: "primary.contrastText",
          px: 0.6,
          py: 0.1,
          borderRadius: 1,
          fontWeight: 700,
          fontSize: "0.92em",
        }}
      >
        {part}
      </Box>
    ) : (
      <span key={idx}>{part}</span>
    ),
  );
}

export function ContactAndNotesColumn({
  conversation,
  notes,
  loadingNotes,
  users,
  departments,
  canRespond,
  canAssign,
  onConversationUpdated,
  onNoteCreated,
  onOpenPauseBot,
}: ContactAndNotesColumnProps) {
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canViewContacts = hasPermission(PERMISOS.contactos.contacto.ver);

  const [tab, setTab] = useState(0);
  const [newTag, setNewTag] = useState("");
  const [asuntoDraft, setAsuntoDraft] = useState(conversation?.asunto ?? "");
  const [selectedMentionIds, setSelectedMentionIds] = useState<number[]>([]);

  const contact360Query = useQuery({
    queryKey: ["contacts", "360", conversation?.contacto_id_ref],
    queryFn: () => fetchContact360(conversation!.contacto_id_ref!),
    enabled: Boolean(conversation?.contacto_id_ref) && canViewContacts,
  });

  const noteForm = useForm<InternalNoteFormValues>({
    resolver: zodResolver(internalNoteSchema),
    defaultValues: { contenido: "" },
  });

  const noteText = useWatch({ control: noteForm.control, name: "contenido" }) ?? "";

  // Detect active @mention query at the end of noteText
  const mentionMatch = useMemo(() => {
    const match = noteText.match(/(?:^|\s)@([A-Za-z0-9._%+-]*)$/);
    return match ? match[1].toLowerCase() : null;
  }, [noteText]);

  const matchingUsers = useMemo(() => {
    if (mentionMatch === null) return [];
    return users
      .filter((u) => u.is_active !== false)
      .filter((u) => {
        const name = (u.nombre_completo || "").toLowerCase();
        const email = u.email.toLowerCase();
        return !mentionMatch || name.includes(mentionMatch) || email.includes(mentionMatch);
      })
      .slice(0, 6);
  }, [users, mentionMatch]);

  const assignMutation = useMutation({
    mutationFn: (payload: { usuario_id?: number | null; departamento_id?: number | null; automatico?: boolean }) =>
      assignConversation(conversation!.id, {
        ...payload,
        automatico: payload.automatico ?? false,
      }),
    onSuccess: (updated) => {
      notifySuccess("Asignación actualizada.");
      onConversationUpdated(updated);
    },
    onError: (err) => notifyError(err, "No se pudo actualizar la asignación."),
  });

  const patchMutation = useMutation({
    mutationFn: (body: {
      estado?: ConversationEstado;
      prioridad?: ConversationPrioridad;
      asunto?: string;
      etiquetas?: string[];
    }) => patchConversation(conversation!.id, body),
    onSuccess: (updated) => {
      notifySuccess("Conversación actualizada.");
      onConversationUpdated(updated);
    },
    onError: (err) => notifyError(err, "No se pudo actualizar la conversación."),
  });

  const noteMutation = useMutation({
    mutationFn: (values: InternalNoteFormValues) =>
      createInternalNote(conversation!.id, {
        contenido: values.contenido,
        menciones_ids: selectedMentionIds,
      }),
    onSuccess: () => {
      notifySuccess("Nota interna guardada.");
      noteForm.reset({ contenido: "" });
      setSelectedMentionIds([]);
      onNoteCreated();
    },
    onError: (err) => notifyError(err, "No se pudo guardar la nota interna."),
  });

  const handleInsertMention = (user: UserItem) => {
    const current = noteForm.getValues("contenido");
    const replaced = current.replace(/(^|\s)@[A-Za-z0-9._%+-]*$/, `$1@${user.email} `);
    noteForm.setValue("contenido", replaced, { shouldValidate: true });
    setSelectedMentionIds((prev) => (prev.includes(user.id) ? prev : [...prev, user.id]));
  };

  if (!conversation) {
    return (
      <Box
        sx={{
          height: "100%",
          borderLeft: { lg: 1 },
          borderColor: "divider",
          bgcolor: "background.paper",
          p: 3,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          textAlign: "center",
        }}
      >
        <Typography variant="body2" color="text.secondary">
          Aquí verás los detalles del contacto, asignación y notas internas con @menciones.
        </Typography>
      </Box>
    );
  }

  const displayName =
    conversation.contacto_nombre || conversation.contacto_telefono || conversation.contacto_external_id;
  const ventana = parseVentana24h(conversation.ventana_24h);
  const sla = parseSlaEstado(conversation.sla_estado);
  const slaMeta = SLA_ESTADO_META[sla.estado];
  const tags = parseTags(conversation.etiquetas);

  const handleAddTag = () => {
    const cleaned = newTag.trim();
    if (!cleaned) return;
    if (tags.includes(cleaned)) {
      setNewTag("");
      return;
    }
    patchMutation.mutate({ etiquetas: [...tags, cleaned] });
    setNewTag("");
  };

  const handleRemoveTag = (tagToRemove: string) => {
    patchMutation.mutate({ etiquetas: tags.filter((t) => t !== tagToRemove) });
  };

  return (
    <Box
      sx={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        borderLeft: { lg: 1 },
        borderColor: "divider",
        bgcolor: "background.paper",
        minWidth: 0,
      }}
    >
      <Tabs
        value={tab}
        onChange={(_, v) => setTab(v)}
        variant="fullWidth"
        sx={{ borderBottom: 1, borderColor: "divider", minHeight: 42 }}
      >
        <Tab
          icon={<User size={15} />}
          iconPosition="start"
          label="Contacto"
          sx={{ minHeight: 42, fontSize: 12.5 }}
        />
        <Tab
          icon={
            <Badge badgeContent={notes.length} color="primary" max={99}>
              <StickyNote size={15} />
            </Badge>
          }
          iconPosition="start"
          label="Notas"
          sx={{ minHeight: 42, fontSize: 12.5 }}
        />
      </Tabs>

      {/* TAB 0: CONTACTO & GESTIÓN */}
      {tab === 0 && (
        <Box sx={{ flex: 1, overflowY: "auto", p: 2, display: "flex", flexDirection: "column", gap: 2 }}>
          {/* Contact summary */}
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
            <Avatar
              src={conversation.contacto_avatar_url || undefined}
              sx={{ width: 46, height: 46, bgcolor: "primary.main", fontWeight: 700 }}
            >
              {displayName.slice(0, 2).toUpperCase()}
            </Avatar>
            <Box sx={{ minWidth: 0 }}>
              <Typography variant="subtitle1" noWrap sx={{ fontWeight: 750 }}>
                {displayName}
              </Typography>
              <Box sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
                <ChannelIcon tipo={conversation.canal_tipo} size={13} />
                <Typography variant="caption" color="text.secondary" noWrap>
                  {conversation.canal_nombre}
                </Typography>
              </Box>
            </Box>
          </Box>

          <Box sx={{ display: "flex", flexDirection: "column", gap: 0.5, fontSize: 12.5 }}>
            <Typography variant="caption" color="text.secondary">
              <strong>ID externo:</strong> <code>{conversation.contacto_external_id}</code>
            </Typography>
            {conversation.contacto_telefono && (
              <Typography variant="caption" color="text.secondary">
                <strong>Teléfono:</strong> {conversation.contacto_telefono}
              </Typography>
            )}
            <Typography variant="caption" color="text.secondary">
              <strong>Creada:</strong> {formatDateTime(conversation.creado_en)}
            </Typography>
            <Typography variant="caption" color="text.secondary">
              <strong>Último mensaje entrante:</strong> {formatDateTime(conversation.ultima_interaccion_entrante_en)}
            </Typography>
          </Box>

          {/* Optional Contact 360 enrichment */}
          {conversation.contacto_id_ref && canViewContacts && (
            <Paper variant="outlined" sx={{ p: 1.5, display: "flex", flexDirection: "column", gap: 0.75 }}>
              <Typography variant="caption" sx={{ fontWeight: 700, textTransform: "uppercase", color: "text.secondary" }}>
                Ficha de Contacto 360°
              </Typography>
              {contact360Query.isLoading ? (
                <Skeleton variant="rounded" height={60} />
              ) : contact360Query.data ? (
                <>
                  <Typography variant="body2" sx={{ fontWeight: 600 }}>
                    {contact360Query.data.contacto.nombre_completo}
                  </Typography>
                  {contact360Query.data.contacto.correo && (
                    <Typography variant="caption" color="text.secondary">
                      Correo: {contact360Query.data.contacto.correo}
                    </Typography>
                  )}
                  {contact360Query.data.contacto.organizacion_aliada_nombre && (
                    <Typography variant="caption" color="text.secondary">
                      Org. aliada: {contact360Query.data.contacto.organizacion_aliada_nombre}
                    </Typography>
                  )}
                  <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap", mt: 0.5 }}>
                    <Chip
                      size="small"
                      icon={<ShieldCheck size={12} />}
                      color={
                        contact360Query.data.contacto.habeas_data_estado === "opt_in"
                          ? "success"
                          : contact360Query.data.contacto.habeas_data_estado === "opt_out"
                            ? "error"
                            : "default"
                      }
                      label={`Datos: ${contact360Query.data.contacto.habeas_data_estado ?? "pendiente"}`}
                      sx={{ height: 20, fontSize: 10.5 }}
                    />
                    <Chip
                      size="small"
                      variant="outlined"
                      label={`Casos: ${contact360Query.data.casos.length}`}
                      sx={{ height: 20, fontSize: 10.5 }}
                    />
                  </Box>
                </>
              ) : (
                <Typography variant="caption" color="text.secondary">
                  Sin datos 360° disponibles.
                </Typography>
              )}
            </Paper>
          )}

          <Divider />

          {/* Assignment Section */}
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
            <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
                <UserCheck size={15} />
                <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                  Asignación
                </Typography>
              </Box>
              {canAssign && (
                <Tooltip title="Ejecutar regla de asignación automática (ACD)">
                  <Button
                    size="small"
                    variant="outlined"
                    startIcon={assignMutation.isPending ? <CircularProgress size={12} /> : <Sparkles size={13} />}
                    disabled={assignMutation.isPending}
                    onClick={() => assignMutation.mutate({ automatico: true })}
                    sx={{ py: 0.2, fontSize: 11 }}
                  >
                    Auto ACD
                  </Button>
                </Tooltip>
              )}
            </Box>

            <FormControl size="small" fullWidth disabled={!canAssign || assignMutation.isPending}>
              <InputLabel>Asesor asignado</InputLabel>
              <Select
                label="Asesor asignado"
                value={conversation.asignado_a ?? ""}
                onChange={(e) => {
                  const val = String(e.target.value);
                  assignMutation.mutate({ usuario_id: val === "" ? null : Number(val) });
                }}
              >
                <MenuItem value="">Sin asignar</MenuItem>
                {users
                  .filter((u) => u.is_active !== false)
                  .map((u) => (
                    <MenuItem key={u.id} value={u.id}>
                      {u.nombre_completo || u.email} {u.en_servicio ? "●" : ""}
                    </MenuItem>
                  ))}
              </Select>
            </FormControl>

            <FormControl size="small" fullWidth disabled={!canAssign || assignMutation.isPending}>
              <InputLabel>Área / Departamento</InputLabel>
              <Select
                label="Área / Departamento"
                value={conversation.departamento ?? ""}
                onChange={(e) => {
                  const val = String(e.target.value);
                  assignMutation.mutate({ departamento_id: val === "" ? null : Number(val) });
                }}
              >
                <MenuItem value="">Sin área</MenuItem>
                {departments.map((d) => (
                  <MenuItem key={d.id} value={d.id}>
                    {d.nombre}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          </Box>

          <Divider />

          {/* Status, Priority, Subject & Tags */}
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
            <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
              Clasificación
            </Typography>

            <Box sx={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 1 }}>
              <FormControl size="small" fullWidth disabled={!canRespond || patchMutation.isPending}>
                <InputLabel>Estado</InputLabel>
                <Select
                  label="Estado"
                  value={conversation.estado ?? "abierta"}
                  onChange={(e) =>
                    patchMutation.mutate({ estado: e.target.value as ConversationEstado })
                  }
                >
                  {(Object.keys(ESTADO_META) as ConversationEstado[]).map((est) => (
                    <MenuItem key={est} value={est}>
                      {ESTADO_META[est].label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>

              <FormControl size="small" fullWidth disabled={!canRespond || patchMutation.isPending}>
                <InputLabel>Prioridad</InputLabel>
                <Select
                  label="Prioridad"
                  value={conversation.prioridad ?? "normal"}
                  onChange={(e) =>
                    patchMutation.mutate({ prioridad: e.target.value as ConversationPrioridad })
                  }
                >
                  {(Object.keys(PRIORIDAD_META) as ConversationPrioridad[]).map((p) => (
                    <MenuItem key={p} value={p}>
                      {PRIORIDAD_META[p].label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Box>

            <Box sx={{ display: "flex", gap: 0.75 }}>
              <TextField
                size="small"
                fullWidth
                label="Asunto"
                disabled={!canRespond}
                value={asuntoDraft}
                onChange={(e) => setAsuntoDraft(e.target.value)}
                onBlur={() => {
                  if (asuntoDraft !== (conversation.asunto ?? "")) {
                    patchMutation.mutate({ asunto: asuntoDraft });
                  }
                }}
              />
            </Box>

            {/* Etiquetas */}
            <Box sx={{ display: "flex", flexDirection: "column", gap: 0.75 }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                <Tag size={13} />
                <Typography variant="caption" sx={{ fontWeight: 700 }}>
                  Etiquetas
                </Typography>
              </Box>
              <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap" }}>
                {tags.length === 0 ? (
                  <Typography variant="caption" color="text.secondary">
                    Sin etiquetas
                  </Typography>
                ) : (
                  tags.map((tag) => (
                    <Chip
                      key={tag}
                      size="small"
                      label={tag}
                      onDelete={canRespond ? () => handleRemoveTag(tag) : undefined}
                      sx={{ height: 22, fontSize: 11 }}
                    />
                  ))
                )}
              </Box>
              {canRespond && (
                <Box sx={{ display: "flex", gap: 0.5 }}>
                  <TextField
                    size="small"
                    fullWidth
                    placeholder="Agregar etiqueta..."
                    value={newTag}
                    onChange={(e) => setNewTag(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        handleAddTag();
                      }
                    }}
                    slotProps={{ input: { sx: { fontSize: 12.5 } } }}
                  />
                  <IconButton size="small" color="primary" onClick={handleAddTag} disabled={!newTag.trim()}>
                    <Plus size={16} />
                  </IconButton>
                </Box>
              )}
            </Box>
          </Box>

          <Divider />

          {/* Ventana 24h + SLA + Bot Cards */}
          <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
            <Paper variant="outlined" sx={{ p: 1.25, display: "flex", flexDirection: "column", gap: 0.5 }}>
              <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                  <Clock size={14} />
                  <Typography variant="caption" sx={{ fontWeight: 700 }}>
                    Ventana 24h
                  </Typography>
                </Box>
                <Chip
                  size="small"
                  color={
                    !ventana.aplica_ventana ? "default" : ventana.abierta ? "success" : "error"
                  }
                  label={
                    !ventana.aplica_ventana
                      ? "No aplica"
                      : ventana.abierta
                        ? "Abierta"
                        : "Expirada"
                  }
                  sx={{ height: 19, fontSize: 10.5 }}
                />
              </Box>
              {ventana.aplica_ventana && (
                <Typography variant="caption" color="text.secondary">
                  {ventana.abierta
                    ? `Restan ${formatRemainingDuration(ventana.segundos_restantes)} · Vence ${formatDateTime(ventana.expira_en)}`
                    : ventana.expira_en
                      ? `Expiró el ${formatDateTime(ventana.expira_en)}`
                      : "Sin interacción entrante registrada"}
                </Typography>
              )}
            </Paper>

            <Paper variant="outlined" sx={{ p: 1.25, display: "flex", flexDirection: "column", gap: 0.5 }}>
              <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <Typography variant="caption" sx={{ fontWeight: 700 }}>
                  Política SLA
                </Typography>
                <Chip size="small" color={slaMeta.color} label={slaMeta.label} sx={{ height: 19, fontSize: 10.5 }} />
              </Box>
              {sla.tiene_sla ? (
                <>
                  <Typography variant="caption" color="text.secondary">
                    1ra respuesta:{" "}
                    {conversation.primera_respuesta_en
                      ? `Cumplida (${formatDateTime(conversation.primera_respuesta_en)})`
                      : `Vence ${formatDateTime(sla.primera_respuesta_vence_en)}`}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    Resolución: {formatDateTime(sla.resolucion_vence_en)}
                  </Typography>
                </>
              ) : (
                <Typography variant="caption" color="text.secondary">
                  Sin política SLA aplicada a esta conversación.
                </Typography>
              )}
            </Paper>

            <Paper variant="outlined" sx={{ p: 1.25, display: "flex", flexDirection: "column", gap: 0.5 }}>
              <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
                  {conversation.bot_pausado_activo ? <BotOff size={14} /> : <Bot size={14} />}
                  <Typography variant="caption" sx={{ fontWeight: 700 }}>
                    Automatización / Bot
                  </Typography>
                </Box>
                <Chip
                  size="small"
                  color={conversation.bot_pausado_activo ? "warning" : "success"}
                  label={conversation.bot_pausado_activo ? "Pausado" : "Activo"}
                  sx={{ height: 19, fontSize: 10.5 }}
                />
              </Box>
              {conversation.bot_pausado_activo ? (
                <Typography variant="caption" color="text.secondary">
                  {conversation.bot_pausado_hasta
                    ? `Hasta ${formatDateTime(conversation.bot_pausado_hasta)}`
                    : "Pausa indefinida"}
                  {conversation.bot_pausado_motivo ? ` · ${conversation.bot_pausado_motivo}` : ""}
                </Typography>
              ) : (
                canRespond && (
                  <Button size="small" variant="text" onClick={onOpenPauseBot} sx={{ alignSelf: "flex-start", px: 0 }}>
                    Pausar bot en este chat
                  </Button>
                )
              )}
            </Paper>
          </Box>
        </Box>
      )}

      {/* TAB 1: NOTAS INTERNAS CON @MENCIONES */}
      {tab === 1 && (
        <Box sx={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0 }}>
          <Box sx={{ flex: 1, overflowY: "auto", p: 1.5, display: "flex", flexDirection: "column", gap: 1.25 }}>
            {loadingNotes ? (
              <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
                <Skeleton variant="rounded" height={72} />
                <Skeleton variant="rounded" height={64} />
              </Box>
            ) : notes.length === 0 ? (
              <Box sx={{ py: 4, textAlign: "center" }}>
                <Typography variant="body2" color="text.secondary">
                  No hay notas internas todavía.
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Usa <code>@correo</code> para mencionar y notificar en tiempo real a un compañero del equipo.
                </Typography>
              </Box>
            ) : (
              notes.map((note) => {
                const mentions = parseMentions(note.menciones_detalle);
                return (
                  <Paper
                    key={note.id}
                    variant="outlined"
                    sx={{
                      p: 1.25,
                      bgcolor: "warning.main",
                      backgroundImage: "linear-gradient(rgba(255,255,255,0.88), rgba(255,255,255,0.88))",
                      color: "#1e293b",
                      borderColor: "warning.light",
                      "[data-mui-color-scheme='dark'] &": {
                        bgcolor: "rgba(245, 158, 11, 0.12)",
                      },
                    }}
                  >
                    <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 1, mb: 0.5 }}>
                      <Typography variant="caption" sx={{ fontWeight: 750 }}>
                        {note.autor_nombre || "Equipo"}
                      </Typography>
                      <Typography variant="caption" sx={{ opacity: 0.75, fontSize: 10.5 }}>
                        {formatDateTime(note.creado_en)}
                      </Typography>
                    </Box>

                    <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", wordBreak: "break-word", fontSize: 13 }}>
                      {renderHighlightedNote(note.contenido)}
                    </Typography>

                    {mentions.length > 0 && (
                      <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap", mt: 0.75 }}>
                        {mentions.map((m) => (
                          <Chip
                            key={m.id}
                            size="small"
                            icon={<AtSign size={11} />}
                            label={m.nombre_completo || m.email}
                            sx={{ height: 19, fontSize: 10.5 }}
                          />
                        ))}
                      </Box>
                    )}
                  </Paper>
                );
              })
            )}
          </Box>

          <Divider />

          {/* Internal Note Composer */}
          <Box sx={{ p: 1.5, position: "relative" }}>
            {!canRespond ? (
              <Alert severity="info" sx={{ py: 0.25, fontSize: 12 }}>
                Solo usuarios con permiso de respuesta pueden crear notas internas.
              </Alert>
            ) : (
              <Box
                component="form"
                onSubmit={noteForm.handleSubmit((v) => noteMutation.mutate(v))}
                sx={{ display: "flex", flexDirection: "column", gap: 1 }}
              >
                {/* Inline @mention autocomplete popover */}
                {matchingUsers.length > 0 && (
                  <Paper
                    elevation={4}
                    variant="outlined"
                    sx={{
                      position: "absolute",
                      bottom: "100%",
                      left: 12,
                      right: 12,
                      mb: 0.5,
                      zIndex: 25,
                      maxHeight: 200,
                      overflowY: "auto",
                    }}
                  >
                    <Box sx={{ px: 1.25, py: 0.6, bgcolor: "action.hover", display: "flex", alignItems: "center", gap: 0.5 }}>
                      <AtSign size={13} />
                      <Typography variant="caption" sx={{ fontWeight: 700 }}>
                        Mencionar compañero
                      </Typography>
                    </Box>
                    <Divider />
                    <List dense disablePadding>
                      {matchingUsers.map((u) => (
                        <ListItemButton key={u.id} onClick={() => handleInsertMention(u)}>
                          <ListItemText
                            primary={u.nombre_completo || u.email}
                            secondary={u.email}
                            slotProps={{
                              primary: { sx: { fontSize: 12.5, fontWeight: 600 } },
                              secondary: { sx: { fontSize: 11 } },
                            }}
                          />
                        </ListItemButton>
                      ))}
                    </List>
                  </Paper>
                )}

                <Controller
                  name="contenido"
                  control={noteForm.control}
                  render={({ field }) => (
                    <TextField
                      {...field}
                      multiline
                      minRows={2}
                      maxRows={4}
                      size="small"
                      fullWidth
                      placeholder="Escribe una nota interna (visible solo al equipo). Escribe @ para mencionar..."
                      error={Boolean(noteForm.formState.errors.contenido)}
                      helperText={noteForm.formState.errors.contenido?.message}
                    />
                  )}
                />

                {selectedMentionIds.length > 0 && (
                  <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap" }}>
                    {selectedMentionIds.map((uid) => {
                      const u = users.find((x) => x.id === uid);
                      if (!u) return null;
                      return (
                        <Chip
                          key={uid}
                          size="small"
                          color="primary"
                          variant="outlined"
                          label={`@${u.nombre_completo || u.email}`}
                          onDelete={() =>
                            setSelectedMentionIds((prev) => prev.filter((id) => id !== uid))
                          }
                          sx={{ height: 20, fontSize: 11 }}
                        />
                      );
                    })}
                  </Box>
                )}

                <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <Typography variant="caption" color="text.secondary">
                    Solo visible internamente
                  </Typography>
                  <Button
                    type="submit"
                    size="small"
                    variant="contained"
                    disabled={noteMutation.isPending}
                    startIcon={noteMutation.isPending ? <CircularProgress size={13} color="inherit" /> : <Send size={13} />}
                  >
                    Guardar nota
                  </Button>
                </Box>
              </Box>
            )}
          </Box>
        </Box>
      )}
    </Box>
  );
}
