import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "@/types/crm.api";
import { useAuthStore } from "@/store/useAuthStore";

declare global {
  interface Window {
    __CIBLE_API_URL__?: string;
  }
}

// Prioridad: configuración de runtime (/runtime-config.js) > variable de compilación > localhost.
export const API_BASE_URL = (
  (typeof window !== "undefined" && window.__CIBLE_API_URL__) ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://localhost:8000"
).replace(/\/$/, "");

let refreshingPromise: Promise<string | null> | null = null;

async function tryRefreshAccessToken(): Promise<string | null> {
  const { refreshToken, setTokens, clearSession } = useAuthStore.getState();
  if (!refreshToken) return null;

  if (!refreshingPromise) {
    refreshingPromise = (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/core/auth/refresh/`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh: refreshToken }),
        });
        if (!res.ok) {
          clearSession();
          return null;
        }
        const data = (await res.json()) as { access: string; refresh: string };
        setTokens(data.access, data.refresh);
        return data.access;
      } catch {
        clearSession();
        return null;
      } finally {
        refreshingPromise = null;
      }
    })();
  }
  return refreshingPromise;
}

const authMiddleware: Middleware = {
  async onRequest({ request }) {
    const token = useAuthStore.getState().accessToken;
    if (token) {
      request.headers.set("Authorization", `Bearer ${token}`);
    }
    return request;
  },
  async onResponse({ request, response }) {
    if (
      response.status === 401 &&
      !request.url.includes("/auth/login/") &&
      !request.url.includes("/auth/refresh/") &&
      !request.url.includes("/auth/google/callback/") &&
      !request.url.includes("/auth/google/verify-2fa/")
    ) {
      const newAccess = await tryRefreshAccessToken();
      if (newAccess) {
        const retry = new Request(request, {
          headers: new Headers(request.headers),
        });
        retry.headers.set("Authorization", `Bearer ${newAccess}`);
        return fetch(retry);
      }
    }
    return response;
  },
};

export const apiClient = createClient<paths>({ baseUrl: API_BASE_URL });
apiClient.use(authMiddleware);

/**
 * Helper para peticiones FormData (subida de logos/avatares) con JWT + auto-refresh.
 */
export async function apiRequestFormData<T>(
  endpoint: string,
  method: "POST" | "PATCH" | "PUT",
  formData: FormData,
): Promise<T> {
  const exec = async (token: string | null) => {
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    return fetch(`${API_BASE_URL}${endpoint}`, {
      method,
      headers,
      body: formData,
    });
  };

  let res = await exec(useAuthStore.getState().accessToken);
  if (res.status === 401) {
    const newAccess = await tryRefreshAccessToken();
    if (newAccess) {
      res = await exec(newAccess);
    }
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw { ...body, status: res.status };
  }
  return body as T;
}
