import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api";

// La organización se resuelve en el backend por el Host de la petición.
export function useMarcaPublica() {
  return useQuery({
    queryKey: ["core", "marca-publica"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/core/branding/");
      if (error || !data) throw error ?? new Error("Sin datos de marca.");
      return data;
    },
  });
}
