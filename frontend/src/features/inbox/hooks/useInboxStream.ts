"use client";

import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { API_BASE_URL } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { notifyInfo, notifyWarning } from "@/utils/notify";
import type { InboxSseEnvelope, SseConnectionStatus } from "../types";

const SSE_EVENTS = [
  "message.created",
  "message.status",
  "conversation.created",
  "conversation.assigned",
  "conversation.read",
  "conversation.bot_paused",
  "conversation.bot_resumed",
  "conversation.resolved",
  "conversation.reopened",
  "note.created",
  "conversation.sla_breached",
] as const;

interface UseInboxStreamOptions {
  enabled: boolean;
  selectedConversationId: number | null;
}

export function useInboxStream({ enabled, selectedConversationId }: UseInboxStreamOptions) {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);
  const currentUserId = useAuthStore((s) => s.user?.id ?? null);

  const [status, setStatus] = useState<SseConnectionStatus>("disconnected");
  const [lastEventAt, setLastEventAt] = useState<string | null>(null);

  const selectedRef = useRef<number | null>(selectedConversationId);
  const userIdRef = useRef<number | null>(currentUserId);

  useEffect(() => {
    selectedRef.current = selectedConversationId;
    userIdRef.current = currentUserId;
  }, [selectedConversationId, currentUserId]);

  useEffect(() => {
    if (!enabled || !accessToken) {
      return;
    }

    let closed = false;
    let source: EventSource | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let retryDelay = 2000;

    const handleEnvelope = (eventName: string, rawData: string) => {
      let envelope: InboxSseEnvelope | null = null;
      try {
        envelope = JSON.parse(rawData) as InboxSseEnvelope;
      } catch {
        return;
      }

      setLastEventAt(new Date().toISOString());
      const convId = envelope?.data?.conversacion_id;

      // Invalidate list & counters on every inbox event
      queryClient.invalidateQueries({ queryKey: ["inbox", "conversaciones"] });
      queryClient.invalidateQueries({ queryKey: ["inbox", "resumen"] });

      if (convId) {
        queryClient.invalidateQueries({ queryKey: ["inbox", "conversacion", convId] });
      }

      if (eventName === "message.created" || eventName === "message.status") {
        if (convId) {
          queryClient.invalidateQueries({ queryKey: ["inbox", "mensajes", convId] });
        }
        if (
          eventName === "message.created" &&
          envelope?.data?.direccion === "entrante" &&
          convId &&
          convId !== selectedRef.current
        ) {
          const preview = (envelope.data.contenido || "").slice(0, 70);
          notifyInfo(`Nuevo mensaje en conversación #${convId}${preview ? `: "${preview}"` : ""}`);
        }
      }

      if (eventName === "conversation.sla_breached") {
        const quien = envelope?.data?.contacto_nombre || `#${convId ?? ""}`;
        notifyWarning(`SLA de primera respuesta vencido en la conversación de ${quien}.`);
      }

      if (eventName === "note.created") {
        if (convId) {
          queryClient.invalidateQueries({ queryKey: ["inbox", "notas", convId] });
        }
        const mencionados = envelope?.data?.mencionados_ids ?? [];
        const autorId = envelope?.data?.autor_id;
        if (
          userIdRef.current &&
          mencionados.includes(userIdRef.current) &&
          autorId !== userIdRef.current
        ) {
          const autor = envelope?.data?.autor_nombre || "Un compañero";
          notifyInfo(`${autor} te mencionó en una nota interna (Conversación #${convId ?? ""}).`);
        }
      }
    };

    const connect = () => {
      if (closed) return;

      const url = `${API_BASE_URL}/api/inbox/stream/?token=${encodeURIComponent(accessToken)}`;
      source = new EventSource(url);

      source.addEventListener("connected", () => {
        if (closed) return;
        retryDelay = 2000;
        setStatus("connected");
      });

      source.onopen = () => {
        if (closed) return;
        retryDelay = 2000;
        setStatus("connected");
      };

      for (const evt of SSE_EVENTS) {
        source.addEventListener(evt, (e) => {
          const msgEvent = e as MessageEvent<string>;
          handleEnvelope(evt, msgEvent.data);
        });
      }

      source.onerror = () => {
        if (closed) return;
        setStatus("reconnecting");
        if (source) {
          source.close();
          source = null;
        }
        if (reconnectTimer) clearTimeout(reconnectTimer);
        reconnectTimer = setTimeout(() => {
          retryDelay = Math.min(retryDelay * 1.5, 15000);
          connect();
        }, retryDelay);
      };
    };

    connect();

    return () => {
      closed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (source) {
        source.close();
        source = null;
      }
    };
  }, [enabled, accessToken, queryClient]);

  const effectiveStatus: SseConnectionStatus =
    !enabled || !accessToken ? "disconnected" : status === "disconnected" ? "connecting" : status;

  return { status: effectiveStatus, lastEventAt };
}
