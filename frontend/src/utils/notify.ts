import { toast } from "sonner";
import { parseApiError } from "@/utils/apiError";

export function notifySuccess(message: string) {
  toast.success(message);
}

export function notifyInfo(message: string) {
  toast.info(message);
}

export function notifyWarning(message: string) {
  toast.warning(message);
}

export function notifyError(error: unknown, fallback = "No se pudo completar la operación.") {
  const parsed = parseApiError(error, fallback);
  toast.error(parsed.message);
  return parsed;
}
