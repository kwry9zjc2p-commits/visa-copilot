"use client";

import { useLocale } from "../context/LocaleContext";
import type { AnalysisStatus, CheckStatus, DossierStatus, FieldMeta } from "../lib/dossiers";
import type { ActionState } from "../lib/automations";

const STATUS_TONE: Record<DossierStatus, string> = {
  to_complete: "bg-amber-100 text-amber-900",
  ready_for_review: "bg-sky-100 text-sky-900",
  waiting_customer: "bg-violet-100 text-violet-900",
  ready_to_ship: "bg-indigo-100 text-indigo-900",
  shipped: "bg-emerald-100 text-emerald-900",
  closed: "bg-slate-200 text-slate-800",
  cancelled: "bg-red-100 text-red-900",
};

export function DossierStatusBadge({ status }: { status: DossierStatus }) {
  const { t } = useLocale();
  return <span className={`badge ${STATUS_TONE[status]}`}>{t(`dossiers.status.${status}`)}</span>;
}

const CHECK_TONE: Record<CheckStatus, string> = {
  present: "badge-ok",
  missing: "bg-red-100 text-red-900",
  to_confirm: "badge-review",
};

export function CheckBadge({ status }: { status: CheckStatus }) {
  const { t } = useLocale();
  return <span className={`badge ${CHECK_TONE[status]}`}>{t(`dossiers.checklist.status.${status}`)}</span>;
}

const ANALYSIS_TONE: Record<AnalysisStatus, string> = {
  not_analyzed: "bg-slate-100 text-slate-800",
  unavailable: "bg-orange-100 text-orange-900",
  no_text: "bg-orange-100 text-orange-900",
  needs_review: "badge-review",
};

export function AnalysisBadge({ status }: { status: string | undefined }) {
  const { t } = useLocale();
  const value = (status && status in ANALYSIS_TONE ? status : "not_analyzed") as AnalysisStatus;
  return <span className={`badge ${ANALYSIS_TONE[value]}`}>{t(`documents.analysis.${value}`)}</span>;
}

const ACTION_TONE: Record<ActionState, string> = {
  to_validate: "badge-review",
  approved_todo: "bg-indigo-100 text-indigo-900",
  done_manually: "badge-ok",
  rejected: "bg-slate-200 text-slate-800",
};

export function ActionStateBadge({ state }: { state: ActionState }) {
  const { t } = useLocale();
  return <span className={`badge ${ACTION_TONE[state]}`}>{t(`approvals.state.${state}`)}</span>;
}

/** Where a value comes from, and whether a person checked it. An estimate is never shown as certain. */
export function SourceBadge({ meta, documentName }: { meta: FieldMeta | undefined; documentName?: string }) {
  const { t } = useLocale();
  if (!meta) return null;
  const review = Boolean(meta.needs_review || meta.candidates?.length);
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <span className="badge bg-slate-100 text-slate-700">
        {t(`dossiers.source.${meta.source}`)}{meta.source === "document" && documentName ? ` · ${documentName}` : ""}
      </span>
      {review ? (
        <span className="badge badge-review">{t("dossiers.source.toReview")}</span>
      ) : meta.source === "text" && !meta.confirmed ? (
        <span className="badge bg-amber-50 text-amber-900">{t("dossiers.source.unconfirmed")}</span>
      ) : meta.source === "text" ? (
        <span className="badge badge-ok">{t("dossiers.source.confirmed")}</span>
      ) : null}
    </span>
  );
}
