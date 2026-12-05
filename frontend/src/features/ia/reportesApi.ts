import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api";
import type { components } from "@/types/crm.api";
import { notifyError, notifySuccess } from "@/utils/notify";

export type ReporteIA = components["schemas"]["AIReport"];
export interface TemaIA { tema: string; mensajes: number; ejemplos: string[] }

async function unwrap<T>(p: Promise<{ data?: unknown; error?: unknown }>): Promise<T> {
  const { data, error } = await p;
  if (error) throw error;
  return data as T;
}

export const useReportesIA = (canal: number | "", soloAlertas = false) =>
  useQuery({
    queryKey: ["ia", "reportes", canal, soloAlertas],
    queryFn: async () => {
      const query = { page_size: 50, ...(canal !== "" && { canal }), ...(soloAlertas && { alerta: "true" }) };
      return (await unwrap<{ results: ReporteIA[] }>(apiClient.GET("/api/ia/reportes/", { params: { query: query as never } }))).results;
    },
  });

export function useGenerarReporteIA() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (canal: number) => unwrap<ReporteIA>(apiClient.POST("/api/ia/reportes/generar/", { body: { canal } as never })),
    onSuccess: () => { notifySuccess("Reporte generado."); qc.invalidateQueries({ queryKey: ["ia", "reportes"] }); },
    onError: (e) => notifyError(e),
  });
}
