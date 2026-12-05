import type { QueryClient } from "@tanstack/react-query";
import { useAuthStore } from "@/store/useAuthStore";
import { entrarComoOrganizacion } from "./api";

/** Cambia la sesión del administrador por un token de soporte de la organización. */
export async function iniciarSoporte(
  queryClient: QueryClient,
  org: { id: number; nombre: string },
): Promise<void> {
  const respuesta = await entrarComoOrganizacion(org.id);
  queryClient.removeQueries();
  useAuthStore.getState().iniciarModoSoporte({
    access: respuesta.access,
    expiraEn: respuesta.expira_en,
    organizacionNombre: org.nombre,
    usuarioEmail: respuesta.usuario_email,
  });
}

/** Restaura la sesión del administrador de plataforma y descarta la caché de la organización. */
export function salirSoporte(queryClient: QueryClient): void {
  queryClient.removeQueries();
  useAuthStore.getState().salirModoSoporte();
}
