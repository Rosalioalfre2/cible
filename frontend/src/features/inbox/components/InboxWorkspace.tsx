"use client";

import { useCallback, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Box, Paper } from "@mui/material";
import { PermissionGuard } from "@/components/auth/PermissionGuard";
import { useAuthStore } from "@/store/useAuthStore";
import { notifyError } from "@/utils/notify";
import { PERMISOS } from "@/utils/permisos";
import {
  fetchConversationById,
  fetchConversationMessages,
  fetchConversations,
  fetchInboxChannels,
  fetchInboxDepartments,
  fetchInboxResumen,
  fetchInboxUsers,
  fetchInternalNotes,
  fetchQuickReplies,
  markConversationRead,
  renderQuickReply,
} from "../api";
import { useInboxStream } from "../hooks/useInboxStream";
import type { Conversation, InboxFilters, QuickReply } from "../types";
import { ContactAndNotesColumn } from "./ContactAndNotesColumn";
import { ConversationListColumn } from "./ConversationListColumn";
import { MessageThreadColumn } from "./MessageThreadColumn";
import { NewConversationDialog } from "./NewConversationDialog";
import { PauseBotDialog } from "./PauseBotDialog";
import { QuickRepliesDialog } from "./QuickRepliesDialog";

const INITIAL_FILTERS: InboxFilters = {
  scope: "todas",
  search: "",
  estado: "",
  tipo_canal: "",
  canal: "",
  departamento: "",
  prioridad: "",
  bot_pausado: "",
  sla_incumplido: "",
  page: 1,
};

export function InboxWorkspace() {
  const queryClient = useQueryClient();
  const hasPermission = useAuthStore((s) => s.hasPermission);

  const canView = hasPermission(PERMISOS.inbox.conversacion.ver);
  const canRespond = hasPermission(PERMISOS.inbox.conversacion.responder);
  const canAssign = hasPermission(PERMISOS.inbox.conversacion.asignar);
  const canViewChannels = hasPermission(PERMISOS.canales.canal.ver);
  const canViewDepartments = hasPermission(PERMISOS.core.departamento.ver);
  const canViewUsers = hasPermission(PERMISOS.core.usuario.ver);

  const [filters, setFilters] = useState<InboxFilters>(INITIAL_FILTERS);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [infoPanelOpen, setInfoPanelOpen] = useState(true);
  const [mobileShowThread, setMobileShowThread] = useState(false);

  const [pauseBotOpen, setPauseBotOpen] = useState(false);
  const [newConvOpen, setNewConvOpen] = useState(false);
  const [quickRepliesOpen, setQuickRepliesOpen] = useState(false);
  const [composerText, setComposerText] = useState("");

  // Main queries
  const conversationsQuery = useQuery({
    queryKey: ["inbox", "conversaciones", filters],
    queryFn: () => fetchConversations(filters),
    enabled: canView,
  });

  const conversations = conversationsQuery.data?.results ?? [];
  const effectiveSelectedId = selectedId ?? conversations[0]?.id ?? null;

  // Real-time SSE stream
  const { status: sseStatus } = useInboxStream({
    enabled: canView,
    selectedConversationId: effectiveSelectedId,
  });

  const resumenQuery = useQuery({
    queryKey: ["inbox", "resumen"],
    queryFn: fetchInboxResumen,
    enabled: canView,
  });

  const selectedDetailQuery = useQuery({
    queryKey: ["inbox", "conversacion", effectiveSelectedId],
    queryFn: () => fetchConversationById(effectiveSelectedId!),
    enabled: canView && effectiveSelectedId !== null,
  });

  const messagesQuery = useQuery({
    queryKey: ["inbox", "mensajes", effectiveSelectedId],
    queryFn: () => fetchConversationMessages(effectiveSelectedId!),
    enabled: canView && effectiveSelectedId !== null,
  });

  const notesQuery = useQuery({
    queryKey: ["inbox", "notas", effectiveSelectedId],
    queryFn: () => fetchInternalNotes(effectiveSelectedId!),
    enabled: canView && effectiveSelectedId !== null,
  });

  // Catalog queries (zero hardcoded catalogs)
  const channelsQuery = useQuery({
    queryKey: ["inbox", "catalog", "canales"],
    queryFn: fetchInboxChannels,
    enabled: canView && canViewChannels,
  });

  const departmentsQuery = useQuery({
    queryKey: ["inbox", "catalog", "departamentos"],
    queryFn: fetchInboxDepartments,
    enabled: canView && canViewDepartments,
  });

  const usersQuery = useQuery({
    queryKey: ["inbox", "catalog", "usuarios"],
    queryFn: fetchInboxUsers,
    enabled: canView && canViewUsers,
  });

  const quickRepliesQuery = useQuery({
    queryKey: ["inbox", "respuestas-rapidas"],
    queryFn: () => fetchQuickReplies(),
    enabled: canView,
  });

  const markReadMutation = useMutation({
    mutationFn: (id: number) => markConversationRead(id),
    onSuccess: (updated) => {
      queryClient.setQueryData(["inbox", "conversacion", updated.id], updated);
      queryClient.invalidateQueries({ queryKey: ["inbox", "conversaciones"] });
      queryClient.invalidateQueries({ queryKey: ["inbox", "resumen"] });
    },
  });

  const activeConversation: Conversation | null =
    selectedDetailQuery.data ??
    conversations.find((c) => c.id === effectiveSelectedId) ??
    null;

  // Mark as read automatically when opening unread conversation
  useEffect(() => {
    if (
      activeConversation &&
      activeConversation.no_leidos > 0 &&
      canRespond &&
      !markReadMutation.isPending
    ) {
      markReadMutation.mutate(activeConversation.id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeConversation?.id, activeConversation?.no_leidos, canRespond]);

  const handleFiltersChange = useCallback((patch: Partial<InboxFilters>) => {
    setFilters((prev) => ({ ...prev, ...patch }));
  }, []);

  const handleSelectConversation = useCallback((conv: Conversation) => {
    setSelectedId(conv.id);
    setComposerText("");
    setMobileShowThread(true);
  }, []);

  const handleConversationUpdated = useCallback(
    (updated: Conversation) => {
      queryClient.setQueryData(["inbox", "conversacion", updated.id], updated);
      queryClient.invalidateQueries({ queryKey: ["inbox", "conversaciones"] });
      queryClient.invalidateQueries({ queryKey: ["inbox", "resumen"] });
    },
    [queryClient],
  );

  const handleMessageSent = useCallback(() => {
    if (effectiveSelectedId) {
      queryClient.invalidateQueries({ queryKey: ["inbox", "mensajes", effectiveSelectedId] });
      queryClient.invalidateQueries({ queryKey: ["inbox", "conversacion", effectiveSelectedId] });
    }
    queryClient.invalidateQueries({ queryKey: ["inbox", "conversaciones"] });
    queryClient.invalidateQueries({ queryKey: ["inbox", "resumen"] });
  }, [queryClient, effectiveSelectedId]);

  const handleNoteCreated = useCallback(() => {
    if (effectiveSelectedId) {
      queryClient.invalidateQueries({ queryKey: ["inbox", "notas", effectiveSelectedId] });
    }
  }, [queryClient, effectiveSelectedId]);

  const handleRefreshAll = useCallback(() => {
    queryClient.invalidateQueries({ queryKey: ["inbox"] });
  }, [queryClient]);

  const handleSelectQuickReplyFromModal = useCallback(
    async (reply: QuickReply) => {
      try {
        const rendered = await renderQuickReply(reply.id, effectiveSelectedId);
        setComposerText((prev) =>
          prev ? `${prev}\n${rendered.contenido_renderizado}` : rendered.contenido_renderizado,
        );
      } catch (err) {
        notifyError(err, "No se pudo renderizar la respuesta rápida.");
      }
    },
    [effectiveSelectedId],
  );

  return (
    <PermissionGuard permission={PERMISOS.inbox.conversacion.ver}>
      <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
        {conversationsQuery.isError && (
          <Alert severity="error">
            No se pudieron cargar las conversaciones de la bandeja. Verifica tu conexión o intenta actualizar.
          </Alert>
        )}

        <Paper
          variant="outlined"
          sx={{
            height: "calc(100vh - 116px)",
            minHeight: 580,
            overflow: "hidden",
            display: "grid",
            gridTemplateColumns: {
              xs: "1fr",
              lg: infoPanelOpen ? "340px minmax(0, 1fr) 330px" : "340px minmax(0, 1fr)",
            },
          }}
        >
          {/* Column 1: Conversation List + Filters */}
          <Box
            sx={{
              display: { xs: mobileShowThread ? "none" : "flex", lg: "flex" },
              flexDirection: "column",
              height: "100%",
              minHeight: 0,
              minWidth: 0,
            }}
          >
            <ConversationListColumn
              conversations={conversations}
              totalPages={conversationsQuery.data?.total_pages ?? 1}
              totalCount={conversationsQuery.data?.count ?? 0}
              loading={conversationsQuery.isLoading}
              resumen={resumenQuery.data}
              resumenLoading={resumenQuery.isLoading}
              filters={filters}
              onFiltersChange={handleFiltersChange}
              selectedId={effectiveSelectedId}
              onSelect={handleSelectConversation}
              channels={channelsQuery.data ?? []}
              departments={departmentsQuery.data ?? []}
              sseStatus={sseStatus}
              canCreate={canRespond && (channelsQuery.data?.length ?? 0) > 0}
              onOpenNew={() => setNewConvOpen(true)}
              onOpenQuickReplies={() => setQuickRepliesOpen(true)}
              onRefresh={handleRefreshAll}
            />
          </Box>

          {/* Column 2: Message Thread + Composer */}
          <Box
            sx={{
              display: { xs: mobileShowThread ? "flex" : "none", lg: "flex" },
              flexDirection: "column",
              height: "100%",
              minHeight: 0,
              minWidth: 0,
            }}
          >
            <MessageThreadColumn
              key={activeConversation?.id ?? "none"}
              conversation={activeConversation}
              messages={messagesQuery.data ?? []}
              loadingMessages={messagesQuery.isLoading}
              quickReplies={quickRepliesQuery.data ?? []}
              canRespond={canRespond}
              composerText={composerText}
              onComposerTextChange={setComposerText}
              onOpenPauseBot={() => setPauseBotOpen(true)}
              onOpenQuickReplies={() => setQuickRepliesOpen(true)}
              onConversationUpdated={handleConversationUpdated}
              onMessageSent={handleMessageSent}
              onBackMobile={() => setMobileShowThread(false)}
              onToggleInfoPanel={() => setInfoPanelOpen((v) => !v)}
              infoPanelOpen={infoPanelOpen}
            />
          </Box>

          {/* Column 3: Contact Info + Assignment + Internal Notes with @mentions */}
          {infoPanelOpen && (
            <Box
              sx={{
                display: { xs: "none", lg: "flex" },
                flexDirection: "column",
                height: "100%",
                minHeight: 0,
                minWidth: 0,
              }}
            >
              <ContactAndNotesColumn
                key={`${activeConversation?.id ?? "none"}-${activeConversation?.asunto ?? ""}`}
                conversation={activeConversation}
                notes={notesQuery.data ?? []}
                loadingNotes={notesQuery.isLoading}
                users={usersQuery.data ?? []}
                departments={departmentsQuery.data ?? []}
                canRespond={canRespond}
                canAssign={canAssign}
                onConversationUpdated={handleConversationUpdated}
                onNoteCreated={handleNoteCreated}
                onOpenPauseBot={() => setPauseBotOpen(true)}
              />
            </Box>
          )}
        </Paper>
      </Box>

      {/* Modals */}
      <PauseBotDialog
        open={pauseBotOpen}
        conversation={activeConversation}
        onClose={() => setPauseBotOpen(false)}
        onPaused={handleConversationUpdated}
      />

      <NewConversationDialog
        open={newConvOpen}
        channels={channelsQuery.data ?? []}
        departments={departmentsQuery.data ?? []}
        onClose={() => setNewConvOpen(false)}
        onCreated={(conv) => {
          setSelectedId(conv.id);
          setMobileShowThread(true);
          handleRefreshAll();
        }}
      />

      <QuickRepliesDialog
        open={quickRepliesOpen}
        quickReplies={quickRepliesQuery.data ?? []}
        departments={departmentsQuery.data ?? []}
        onClose={() => setQuickRepliesOpen(false)}
        onSelectReply={activeConversation && canRespond ? handleSelectQuickReplyFromModal : undefined}
      />
    </PermissionGuard>
  );
}
