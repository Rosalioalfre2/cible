import dayjs from "dayjs";
import customParseFormat from "dayjs/plugin/customParseFormat";

dayjs.extend(customParseFormat);

export function formatDate(value?: string | Date | null): string {
  if (!value) return "—";
  const d = dayjs(value);
  return d.isValid() ? d.format("DD/MM/YYYY") : "—";
}

export function formatDateTime(value?: string | Date | null): string {
  if (!value) return "—";
  const d = dayjs(value);
  return d.isValid() ? d.format("DD/MM/YYYY HH:mm") : "—";
}

/** Solo la hora, "HH:mm" (el día va en el separador del chat). */
export function formatTime(value?: string | Date | null): string {
  if (!value) return "";
  const d = dayjs(value);
  return d.isValid() ? d.format("HH:mm") : "";
}

/** "Hoy", "Ayer" o dd/mm/yyyy. */
export function formatDayLabel(value?: string | Date | null): string {
  const d = dayjs(value);
  if (!d.isValid()) return "";
  const hoy = dayjs();
  if (d.isSame(hoy, "day")) return "Hoy";
  if (d.isSame(hoy.subtract(1, "day"), "day")) return "Ayer";
  return d.format("DD/MM/YYYY");
}

/** Interpreta "dd/mm/yyyy HH:mm" (estricto). Devuelve null si el texto no es válido. */
export function parseDateTime(text: string): Date | null {
  const d = dayjs(text.trim(), "DD/MM/YYYY HH:mm", true);
  return d.isValid() ? d.toDate() : null;
}
