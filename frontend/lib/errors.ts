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

const KNOWN_CODES = new Set([
  "not_tested", "not_approved", "no_trigger", "integration_required", "pause_first", "not_active",
  "not_configured", "empty_input", "reference_missing", "invalid_answer", "invalid_trigger",
  "sector_required", "template_not_for_sector", "sector_unavailable", "limit_reached",
  "already_decided", "unknown_template",
]);

/** Maps a machine-readable API error code (never the raw detail) to a localized key. */
export function errorKeyForResult(result: { status: number; code?: string }): MessageKey {
  if (result.code && KNOWN_CODES.has(result.code)) return `errors.code.${result.code}` as MessageKey;
  return errorKeyForStatus(result.status);
}
