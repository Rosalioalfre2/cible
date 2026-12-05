// Configuración leída al arrancar el contenedor (no al compilar), para poder publicar una sola imagen.
export const dynamic = "force-dynamic";

export function GET() {
  const apiUrl = process.env.CIBLE_API_URL ?? "";
  return new Response(`window.__CIBLE_API_URL__=${JSON.stringify(apiUrl)};`, {
    headers: { "content-type": "application/javascript", "cache-control": "no-store" },
  });
}
