"use client";

import { useEffect, useMemo, useState } from "react";
import { AppRouterCacheProvider } from "@mui/material-nextjs/v15-appRouter";
import { CssBaseline, ThemeProvider, createTheme } from "@mui/material";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NuqsAdapter } from "nuqs/adapters/next/app";
import { Toaster } from "sonner";
import { useMarcaPublica } from "@/lib/marca";
import { useAuthStore } from "@/store/useAuthStore";
import { notifyError } from "@/utils/notify";

export function AppProviders({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            retry: 1,
            refetchOnWindowFocus: false,
          },
        },
      }),
  );

  const themeMode = useAuthStore((s) => s.themeMode);
  const branding = useAuthStore((s) => s.branding);

  // Actualizar título y favicon dinámicamente según configuración de marca
  useEffect(() => {
    if (!branding) return;
    document.title = branding.nombre || "CRM Comunicación";
    if (branding.favicon_url) {
      let link = document.querySelector<HTMLLinkElement>("link[rel='icon']");
      if (!link) {
        link = document.createElement("link");
        link.rel = "icon";
        document.head.appendChild(link);
      }
      link.href = branding.favicon_url;
    }
  }, [branding]);

  const theme = useMemo(
    () =>
      createTheme({
        palette: {
          mode: themeMode,
          primary: {
            main: branding?.color_primario || "#0d9488",
          },
          secondary: {
            main: branding?.color_secundario || "#2563eb",
          },
          background:
            themeMode === "dark"
              ? { default: "#0b0f17", paper: "#131926" }
              : { default: "#f8fafc", paper: "#ffffff" },
        },
        shape: { borderRadius: 10 },
        typography: {
          fontFamily:
            '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif',
        },
        components: {
          MuiButton: {
            styleOverrides: {
              root: { textTransform: "none", fontWeight: 600 },
            },
          },
          MuiPaper: {
            styleOverrides: {
              root: { backgroundImage: "none" },
            },
          },
        },
      }),
    [themeMode, branding?.color_primario, branding?.color_secundario],
  );

  return (
    <AppRouterCacheProvider>
      <QueryClientProvider client={queryClient}>
        <NuqsAdapter>
          <ThemeProvider theme={theme}>
            <CssBaseline />
            <SincronizarMarca />
            {children}
            <Toaster position="top-right" richColors theme={themeMode} />
          </ThemeProvider>
        </NuqsAdapter>
      </QueryClientProvider>
    </AppRouterCacheProvider>
  );
}

// Guarda en el store la marca de la organización del dominio actual y avisa si no se pudo cargar.
function SincronizarMarca() {
  const { data, error } = useMarcaPublica();
  const setBranding = useAuthStore((s) => s.setBranding);

  useEffect(() => {
    if (data) setBranding(data);
  }, [data, setBranding]);

  useEffect(() => {
    if (error) {
      setBranding(null);
      notifyError(error, "No se pudo cargar la marca de la organización.");
    }
  }, [error, setBranding]);

  return null;
}
