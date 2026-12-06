import { API_URL } from "./api";
import { authedFetch } from "./auth";
import type { PendingAction } from "./automations";

export type DossierKind = "order" | "shipment";
export const DOSSIER_KINDS: DossierKind[] = ["order", "shipment"];
/** Progress of an export order, from reception to shipment. Always chosen by the user. */
export type DossierStatus = "to_complete" | "ready_for_review" | "waiting_customer" | "ready_to_ship" | "shipped" | "closed" | "cancelled";
export const DOSSIER_STATUSES: DossierStatus[] = ["to_complete", "ready_for_review", "waiting_customer", "ready_to_ship", "shipped", "closed", "cancelled"];
/** Statuses after which a follow-up or a progress hint is no longer relevant. */
export const FINAL_STATUSES: DossierStatus[] = ["shipped", "closed", "cancelled"];
export const MAX_PASTED_CHARS = 20_000;
/** Drafts linked to the dossier. "done" counts only follow-ups the user marked as sent themself. */
export type FollowUps = { pending: number; to_send: number; done: number; last_done_at: string | null };
export type ImportResult = { dossier: Dossier; filled: string[]; conflicts: { field: string; current: string | null; found: string | null }[] };
export const INCOTERMS = ["EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"];
export type CheckStatus = "present" | "missing" | "to_confirm";
export const CHECK_STATUSES: CheckStatus[] = ["present", "missing", "to_confirm"];
export const EXPORT_DOCUMENT_TYPES = [
  "commercial_invoice", "packing_list", "certificate_of_origin", "eur1", "bill_of_lading",
  "phytosanitary_certificate", "insurance_certificate", "export_declaration",
];

export const FIELD_KEYS = [
  "reference", "client_name", "client_contact", "order_date", "requested_date", "destination",
  "incoterm", "incoterm_place", "currency", "total_amount", "payment_terms", "notes",
] as const;
export type FieldKey = (typeof FIELD_KEYS)[number];
export type DossierFields = Record<FieldKey, string | null>;

export type FieldSource = "manual" | "text" | "document";
export type FieldMeta = {
  source: FieldSource;
  confirmed: boolean;
  needs_review?: boolean;
  reason?: string | null;
  candidates?: string[];
  run_id?: number | null;
  document_id?: string | null;
  updated_at?: string;
};

export type DossierItem = {
  product: string;
  quantity: string | null;
  unit: string | null;
  unit_price: string | null;
  source: FieldSource;
  needs_review: boolean;
};

export type ChecklistEntry = {
  id: number;
  label: string;
  doc_type: string | null;
  status: CheckStatus;
  source: "manual" | "text";
  note: string | null;
  document_id: string | null;
  position: number;
  updated_at: string | null;
};

export type AnalysisStatus = "not_analyzed" | "unavailable" | "no_text" | "needs_review";
export type LinkedDocument = {
  id: string;
  filename: string;
  mime_type: string;
  size: number;
  uploaded_at: string | null;
  analysis_status: AnalysisStatus;
  added_at: string | null;
};

export type Dossier = {
  id: number;
  kind: DossierKind;
  status: DossierStatus;
  fields: DossierFields;
  field_meta: Partial<Record<FieldKey, FieldMeta>>;
  items: DossierItem[];
  checklist: ChecklistEntry[];
  documents: LinkedDocument[];
  fields_to_review: string[];
  empty_fields: string[];
  checklist_open: number;
  suggested_status?: DossierStatus | null;
  follow_ups?: FollowUps;
  version: number;
  source_run_id: number | null;
  archived_at: string | null;
  created_at: string | null;
  updated_at: string | null;
  actions?: PendingAction[];
};

export type DossierPage = { items: Dossier[]; total: number; page: number; page_size: number };
export type Draft = { kind: "missing_documents" | "clarification"; language: string; to: string | null; subject: string; body: string; dossier_version: number };
export type ExportColumn = { key: string; label: string };
export type ExportPreview = { columns: ExportColumn[]; available: ExportColumn[]; rows: string[][]; total: number; max_rows: number };

export type ListFilters = { q?: string; status?: string; kind?: string; archived?: "false" | "true" | "all"; review?: boolean; page?: number; page_size?: number };

export function filterQuery(filters: ListFilters): string {
  const params = new URLSearchParams();
  if (filters.q?.trim()) params.set("q", filters.q.trim());
  if (filters.status) params.set("status", filters.status);
  if (filters.kind) params.set("kind", filters.kind);
  if (filters.archived && filters.archived !== "false") params.set("archived", filters.archived);
  if (filters.review) params.set("review", "true");
  if (filters.page && filters.page > 1) params.set("page", String(filters.page));
  if (filters.page_size) params.set("page_size", String(filters.page_size));
  const query = params.toString();
  return query ? `?${query}` : "";
}

export const patch = (body: unknown): RequestInit => ({ method: "PATCH", body: JSON.stringify(body) });
export const del = (): RequestInit => ({ method: "DELETE" });

/** Downloads the CSV through the authenticated session (the cookie is never exposed to a link). */
export async function downloadCsv(query: string): Promise<{ ok: true } | { ok: false; status: number; code?: string }> {
  let response: Response;
  try {
    response = await authedFetch(`${API_URL}/api/dossiers/export.csv${query}`);
  } catch {
    return { ok: false, status: 0 };
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: { code?: string } } | null;
    return { ok: false, status: response.status, code: body?.detail?.code };
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "dossiers.csv";
  saveBlob(blob, filename);
  return { ok: true };
}

export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

/** Plain-text download of a draft, so it can be used outside the application. */
export function downloadDraft(draft: { to?: string | null; subject: string; body: string }, filename: string) {
  const header = draft.to ? `To: ${draft.to}\n` : "";
  saveBlob(new Blob([`${header}Subject: ${draft.subject}\n\n${draft.body}\n`], { type: "text/plain;charset=utf-8" }), filename);
}

/** Display a decimal string with the locale separators, without rounding or changing it. */
export function formatDecimal(value: string | null, locale: string): string {
  if (!value) return "";
  const [whole, decimals] = value.split(".");
  const grouped = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(Number(whole));
  if (!decimals) return grouped;
  const separator = new Intl.NumberFormat(locale).format(1.5).charAt(1);
  return `${grouped}${separator}${decimals}`;
}
