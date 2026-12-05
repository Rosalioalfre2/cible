"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { components } from "@/types/crm.api";

export type MeUser = components["schemas"]["Me"];
export type PublicBranding = components["schemas"]["PublicBranding"];

/** Sesión del administrador de plataforma guardada mientras dura el modo "entrar como". */
export interface SesionSoporte {
  accessAdmin: string;
  refreshAdmin: string | null;
  userAdmin: MeUser | null;
  organizacionNombre: string;
  usuarioEmail: string;
  expiraEn: string;
}

interface IniciarSoporteInput {
  access: string;
  expiraEn: string;
  organizacionNombre: string;
  usuarioEmail: string;
}

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: MeUser | null;
  branding: PublicBranding | null;
  themeMode: "dark" | "light";
  hydrated: boolean;
  sesionSoporte: SesionSoporte | null;
  iniciarModoSoporte: (input: IniciarSoporteInput) => void;
  salirModoSoporte: () => void;
  setSession: (access: string, refresh: string, user: MeUser) => void;
  setTokens: (access: string, refresh: string) => void;
  setUser: (user: MeUser) => void;
  setBranding: (branding: PublicBranding | null) => void;
  toggleTheme: () => void;
  setThemeMode: (mode: "dark" | "light") => void;
  clearSession: () => void;
  hasPermission: (code: string) => boolean;
  setHydrated: (value: boolean) => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      branding: null,
      themeMode: "dark",
      hydrated: false,
      sesionSoporte: null,

      iniciarModoSoporte: ({ access, expiraEn, organizacionNombre, usuarioEmail }) => {
        const s = get();
        if (!s.accessToken) return;
        set({
          sesionSoporte: {
            accessAdmin: s.accessToken,
            refreshAdmin: s.refreshToken,
            userAdmin: s.user,
            organizacionNombre,
            usuarioEmail,
            expiraEn,
          },
          accessToken: access,
          refreshToken: null,
          user: null,
        });
      },

      salirModoSoporte: () => {
        const sesion = get().sesionSoporte;
        if (!sesion) return;
        set({
          accessToken: sesion.accessAdmin,
          refreshToken: sesion.refreshAdmin,
          user: sesion.userAdmin,
          sesionSoporte: null,
        });
      },

      setSession: (access, refresh, user) =>
        set({
          accessToken: access,
          refreshToken: refresh,
          user,
          branding: user.organizacion_detalle ?? get().branding,
        }),

      setTokens: (access, refresh) => set({ accessToken: access, refreshToken: refresh }),

      setUser: (user) =>
        set({
          user,
          branding: user.organizacion_detalle ?? get().branding,
        }),

      setBranding: (branding) => set({ branding }),

      toggleTheme: () =>
        set((s) => ({ themeMode: s.themeMode === "dark" ? "light" : "dark" })),

      setThemeMode: (mode) => set({ themeMode: mode }),

      clearSession: () =>
        set({
          accessToken: null,
          refreshToken: null,
          user: null,
          sesionSoporte: null,
        }),

      hasPermission: (code) => {
        const user = get().user;
        if (!user) return false;
        if (user.is_superuser) return true;
        return user.permisos.includes(code);
      },

      setHydrated: (value) => set({ hydrated: value }),
    }),
    {
      name: "crm-meta-session-v1",
      partialize: (s) => ({
        accessToken: s.accessToken,
        refreshToken: s.refreshToken,
        user: s.user,
        branding: s.branding,
        themeMode: s.themeMode,
        sesionSoporte: s.sesionSoporte,
      }),
      onRehydrateStorage: () => (state) => {
        state?.setHydrated(true);
      },
    },
  ),
);
