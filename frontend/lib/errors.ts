import type { MessageKey } from "./i18n";

/**
 * Maps an HTTP status to a user-facing, localized message key.
 * The backend `detail` field is deliberately never shown: it can be technical,
 * untranslated, or leak implementation details (stack traces, OCR engine errors…).
 */
export function errorKeyForStatus(status: number | undefined): MessageKey {
  if (status === undefined || status === 0) return "errors.network";
  if (status === 401) return "errors.session";
  if (status === 403) return "errors.forbidden";
  if (status === 404) return "errors.notFound";
  if (status === 429) return "errors.tooMany";
  if (status >= 500) return "errors.server";
  return "errors.generic";
}
