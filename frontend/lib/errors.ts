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
  "invalid_field", "stale_version", "archived", "archive_first", "nothing_to_draft", "nothing_to_import",
  "run_not_found", "document_not_found", "not_approved_action", "already_done", "export_too_large", "invalid_filter",
]);

const KNOWN_REASONS = new Set([
  "invalid_number", "ambiguous_number", "too_many_decimals", "out_of_range", "invalid_date", "unknown_incoterm",
  "invalid_currency", "too_long", "required", "invalid_email", "document_not_linked",
]);

/** Localized explanation for a field-level validation error (`detail.reason`), if known. */
export function reasonKey(reason: string | undefined): MessageKey | null {
  return reason && KNOWN_REASONS.has(reason) ? (`errors.reason.${reason}` as MessageKey) : null;
}

/** Maps a machine-readable API error code (never the raw detail) to a localized key. */
export function errorKeyForResult(result: { status: number; code?: string }): MessageKey {
  if (result.code && KNOWN_CODES.has(result.code)) return `errors.code.${result.code}` as MessageKey;
  return errorKeyForStatus(result.status);
}
