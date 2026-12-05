import { apiClient } from "@/lib/api";
import type { components } from "@/types/crm.api";

export type BackupStatusResponse = components["schemas"]["BackupStatusResponse"];
export type BackupItem = components["schemas"]["BackupItem"];

export async function getBackupsStatus(): Promise<BackupStatusResponse> {
  const { data, error } = await apiClient.GET("/api/core/respaldos/");
  if (error || !data) throw error;
  return data;
}
