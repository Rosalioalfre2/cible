import dayjs from "dayjs";
import customParseFormat from "dayjs/plugin/customParseFormat";

dayjs.extend(customParseFormat);

/**
 * Convierte fecha ISO (YYYY-MM-DD o ISO datetime) a dd/mm/yyyy para inputs de UI.
 */
export function isoToDisplayDate(value?: string | null): string {
  if (!value) return "";
  const isoMatch = /^(\d{4})-(\d{2})-(\d{2})/.exec(value.trim());
  if (isoMatch) {
    return `${isoMatch[3]}/${isoMatch[2]}/${isoMatch[1]}`;
  }
  const d = dayjs(value);
  return d.isValid() ? d.format("DD/MM/YYYY") : "";
}

/**
 * Convierte fecha dd/mm/yyyy (o YYYY-MM-DD) a YYYY-MM-DD para enviar a la API.
 * Devuelve null si el formato es inválido.
 */
export function displayDateToIso(value?: string | null): string | null {
  const raw = (value ?? "").trim();
  if (!raw) return "";
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
    const d = dayjs(raw, "YYYY-MM-DD", true);
    return d.isValid() ? raw : null;
  }
  const d = dayjs(raw, "DD/MM/YYYY", true);
  if (!d.isValid()) return null;
  return d.format("YYYY-MM-DD");
}

export function isValidDisplayDate(value?: string | null): boolean {
  const raw = (value ?? "").trim();
  if (!raw) return true;
  return displayDateToIso(raw) !== null;
}

/**
 * Convierte ISO datetime a dd/mm/yyyy y HH:mm separados.
 */
export function splitIsoDateTime(value?: string | null): { date: string; time: string } {
  if (!value) return { date: "", time: "" };
  const d = dayjs(value);
  if (!d.isValid()) return { date: "", time: "" };
  return { date: d.format("DD/MM/YYYY"), time: d.format("HH:mm") };
}

/**
 * Combina dd/mm/yyyy + HH:mm (opcional) a ISO string.
 */
export function combineDisplayDateTimeToIso(dateStr?: string | null, timeStr?: string | null): string | null {
  const isoDate = displayDateToIso(dateStr);
  if (!isoDate) return null;
  const cleanTime = (timeStr ?? "").trim() || "12:00";
  const combined = dayjs(`${isoDate} ${cleanTime}`, "YYYY-MM-DD HH:mm", true);
  if (!combined.isValid()) return null;
  return combined.toISOString();
}
