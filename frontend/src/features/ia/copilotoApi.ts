import { apiClient } from "@/lib/api";
import { unwrap } from "./api";

export const sugerirRespuestas = (conversacionId: number) =>
  unwrap(apiClient.POST("/api/ia/conversaciones/{id}/sugerencias/", { params: { path: { id: conversacionId } } }));

export const resumirConversacion = (conversacionId: number) =>
  unwrap(apiClient.POST("/api/ia/conversaciones/{id}/resumen/", { params: { path: { id: conversacionId } } }));
