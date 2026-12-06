import { API_URL } from "./api";
import { authedFetch } from "./auth";
import type { Locale } from "./i18n";

export type Sector = "exporter" | "law_firm" | "agency" | "other";
export const SECTORS: Sector[] = ["exporter", "law_firm", "agency", "other"];
export type SectorStatus = "available" | "limited" | "coming_soon";

export type TemplateSummary = { id: string; sector: Sector; title: string; description: string; example: string };
export type CatalogSector = { id: Sector; status: SectorStatus; label: string; note?: string; templates: TemplateSummary[] };
export type Catalog = { sectors: CatalogSector[]; limits: { description: number; input: number } };

export type Profile = { email: string; is_admin: boolean; mfa_enabled: boolean; business_sector: Sector | null };

export type AutomationStatus = "draft" | "configured" | "tested" | "approved" | "active" | "paused";
export type TriggerMode = "on_demand" | "scheduled" | "event";
export type Frequency = "daily" | "weekdays" | "weekly";
export type Trigger = { mode: TriggerMode; schedule?: { frequency: Frequency; time: string; weekday?: number }; event?: string };

export type QuestionOption = { value: string; label: string };
export type Question = {
  id: string;
  type: "choice" | "multi" | "text" | "document";
  required: boolean;
  label: string;
  hint?: string;
  default?: string | string[];
  options?: QuestionOption[];
  show_if?: Record<string, string>;
  max_length?: number;
};
export type Answers = Record<string, string | string[] | undefined>;

export type ProposalStep = { id: string; kind: "input" | "auto" | "approval"; label: string; connection: string | null };
export type ProposalConnection = { id: string; label: string; kind: "internal" | "external"; status: "available" | "not_available" };
export type Proposal = { steps: ProposalStep[]; connections: ProposalConnection[]; permissions: string[]; forbidden: string[]; approvals: string[] };

export type ExtractedField = { key: string; label: string; value: string | string[] | null; confidence: number; needs_review: boolean };
export type EmailDraft = { subject: string; body: string; language: string };
export type ProposedAction = { type: "send_email" | "update_record"; label: string; requires_approval: boolean; payload: Record<string, unknown> };
export type RunOutput = {
  fields: ExtractedField[];
  missing: string[];
  record: Record<string, unknown> | null;
  draft: EmailDraft | null;
  documents: { present: string[]; missing: string[] } | null;
  category: string | null;
  warnings: string[];
  proposed_actions: ProposedAction[];
};
export type Run = { id: number; kind: "test" | "live"; status: "completed" | "needs_review"; input_excerpt: string | null; output: RunOutput; created_at: string | null };

export type AutomationSummary = {
  id: number;
  name: string;
  description: string;
  template: TemplateSummary;
  status: AutomationStatus;
  trigger: Trigger | null;
  pending_actions: number;
  created_at: string | null;
  updated_at: string | null;
  approved_at: string | null;
};
export type AutomationDetail = AutomationSummary & {
  questions: Question[];
  answers: Answers;
  answers_saved: boolean;
  proposal: Proposal | null;
  missing_integrations: { id: string; label: string }[];
  activation_blockers: string[];
  last_test: Run | null;
  test_is_current: boolean;
};

export type ActionState = "to_validate" | "approved_todo" | "done_manually" | "rejected";

/** Display state of an action; falls back on the legacy status when the API omits `state`. */
export function actionState(action: { state?: ActionState | null; status: string; execution?: string | null }): ActionState {
  if (action.state) return action.state;
  if (action.status === "pending") return "to_validate";
  if (action.status === "rejected") return "rejected";
  return action.execution === "done_manually" ? "done_manually" : "approved_todo";
}
export type PendingAction = {
  id: number;
  automation_id: number | null;
  automation_name: string | null;
  run_id: number | null;
  dossier_id: number | null;
  dossier_reference: string | null;
  dossier_outdated: boolean;
  type: "send_email" | "update_record";
  payload: { label?: string; kind?: string; to?: string | null; subject?: string; body?: string; language?: string; edited?: boolean; target?: string; values?: Record<string, unknown>; labels?: Record<string, string> };
  status: "pending" | "approved" | "rejected";
  execution: "not_executed" | "manual_required" | "done_manually";
  state?: ActionState;
  decided_at: string | null;
  done_at: string | null;
  done_by: string | null;
  created_at: string | null;
};
export type DocumentSummary = { id: string; filename: string; mime_type?: string; size?: number; uploaded_at?: string | null; analysis_status?: string; dossier_ids?: number[] };
export type ActivityEntry = { id: number; action: string; entity_type: string; entity_id: string; created_at: string | null };
export type MatchResult =
  | { status: "matched"; template_id: string; template: TemplateSummary; alternatives: TemplateSummary[] }
  | { status: "out_of_scope"; reason: string }
  | { status: "sector_unavailable"; sector: string }
  | { status: "too_short" };

/** Result of an API call. `code` comes from `detail.code`; the raw detail is never displayed. */
export type ApiResult<T> =
  | { ok: true; status: number; data: T }
  | { ok: false; status: number; code?: string; field?: string; reason?: string };

export async function api<T>(path: string, init: RequestInit = {}, locale?: Locale): Promise<ApiResult<T>> {
  const url = new URL(`${API_URL}${path}`);
  if (locale) url.searchParams.set("lang", locale);
  let response: Response;
  try {
    response = await authedFetch(url.toString(), {
      ...init,
      headers: init.body ? { "Content-Type": "application/json", ...(init.headers ?? {}) } : init.headers,
    });
  } catch {
    return { ok: false, status: 0 };
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body && typeof body === "object" ? (body as { detail?: unknown }).detail : undefined;
    if (detail && typeof detail === "object") {
      const { code, field, reason } = detail as { code?: unknown; field?: unknown; reason?: unknown };
      return {
        ok: false,
        status: response.status,
        code: typeof code === "string" ? code : undefined,
        field: typeof field === "string" ? field : undefined,
        reason: typeof reason === "string" ? reason : undefined,
      };
    }
    return { ok: false, status: response.status };
  }
  return { ok: true, status: response.status, data: body as T };
}

export const post = (body?: unknown): RequestInit => ({ method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export function questionVisible(question: Question, answers: Answers): boolean {
  if (!question.show_if) return true;
  return Object.entries(question.show_if).every(([key, value]) => answers[key] === value);
}
