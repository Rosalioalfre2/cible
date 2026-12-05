export interface ParsedApiError {
  message: string;
  fieldErrors: Record<string, string[]>;
  status?: number;
}

export function parseApiError(error: unknown, fallback = "Ocurrió un error al procesar la solicitud."): ParsedApiError {
  if (!error) return { message: fallback, fieldErrors: {} };

  if (typeof error === "object" && error !== null) {
    const obj = error as Record<string, unknown>;
    const detail = typeof obj.detail === "string" && obj.detail.trim() ? obj.detail : null;
    const rawErrors =
      typeof obj.errors === "object" && obj.errors !== null
        ? (obj.errors as Record<string, unknown>)
        : {};

    const fieldErrors: Record<string, string[]> = {};
    for (const [k, v] of Object.entries(rawErrors)) {
      if (Array.isArray(v)) {
        fieldErrors[k] = v.map(String);
      } else if (typeof v === "string") {
        fieldErrors[k] = [v];
      }
    }

    if (detail) {
      return {
        message: detail,
        fieldErrors,
        status: typeof obj.status === "number" ? obj.status : undefined,
      };
    }

    const firstFieldMsg = Object.values(fieldErrors)[0]?.[0];
    if (firstFieldMsg) {
      return { message: firstFieldMsg, fieldErrors };
    }
  }

  if (error instanceof Error && error.message && !error.message.startsWith("Failed to fetch")) {
    return { message: error.message, fieldErrors: {} };
  }

  return { message: fallback, fieldErrors: {} };
}
