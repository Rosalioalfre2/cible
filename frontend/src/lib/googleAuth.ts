import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api";

export const GOOGLE_OAUTH_MODE_KEY = "cible_google_oauth_mode";
export type GoogleOAuthMode = "login" | "link";

export function getGoogleRedirectUri(): string {
  return `${window.location.origin}/login/google/callback`;
}

export function setGoogleOAuthMode(mode: GoogleOAuthMode): void {
  try {
    sessionStorage.setItem(GOOGLE_OAUTH_MODE_KEY, mode);
  } catch {
    // sessionStorage puede no estar disponible en modos restringidos
  }
}

export function consumeGoogleOAuthMode(): GoogleOAuthMode {
  try {
    const val = sessionStorage.getItem(GOOGLE_OAUTH_MODE_KEY);
    sessionStorage.removeItem(GOOGLE_OAUTH_MODE_KEY);
    return val === "link" ? "link" : "login";
  } catch {
    return "login";
  }
}

export function useAuthProviders() {
  return useQuery({
    queryKey: ["core", "auth", "providers"],
    staleTime: 5 * 60_000,
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/core/auth/providers/");
      if (error || !data) throw error ?? new Error("No se pudieron consultar los métodos de acceso.");
      return data;
    },
  });
}
