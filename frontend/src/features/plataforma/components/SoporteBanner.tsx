"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Alert, AlertTitle, Button } from "@mui/material";
import { useAuthStore } from "@/store/useAuthStore";
import { formatDateTime } from "@/utils/format";
import { notifyInfo } from "@/utils/notify";
import { salirSoporte } from "../sesionSoporte";

/** Aviso visible mientras la sesión es un token de soporte ("entrar como"). Caduca solo. */
export function SoporteBanner() {
  const sesion = useAuthStore((s) => s.sesionSoporte);
  const queryClient = useQueryClient();
  const router = useRouter();
  const expiraEn = sesion?.expiraEn;

  useEffect(() => {
    if (!expiraEn) return;
    const restante = new Date(expiraEn).getTime() - Date.now();
    const timer = setTimeout(() => {
      salirSoporte(queryClient);
      notifyInfo("El modo soporte ha caducado. Se restauró tu sesión de plataforma.");
      router.replace("/plataforma");
    }, Math.max(restante, 0));
    return () => clearTimeout(timer);
  }, [expiraEn, queryClient, router]);

  if (!sesion) return null;

  const salir = () => {
    salirSoporte(queryClient);
    router.replace("/plataforma");
  };

  return (
    <Alert
      severity="warning"
      variant="filled"
      sx={{ mb: 2, alignItems: "center" }}
      action={
        <Button color="inherit" size="small" onClick={salir} sx={{ fontWeight: 700 }}>
          Salir del modo soporte
        </Button>
      }
    >
      <AlertTitle sx={{ fontWeight: 800 }}>Modo soporte activo</AlertTitle>
      Estás viendo <strong>{sesion.organizacionNombre}</strong> como {sesion.usuarioEmail}. Caduca el{" "}
      {formatDateTime(sesion.expiraEn)}.
    </Alert>
  );
}
