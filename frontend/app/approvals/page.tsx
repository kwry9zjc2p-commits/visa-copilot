"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Loader } from "../../components/Loader";
import { DraftView } from "../../components/RunResult";
import { EmptyState, ErrorState, Icon, PageHeader } from "../../components/ui";
import { useLocale } from "../../context/LocaleContext";
import { useToast } from "../../context/ToastContext";
import { api, post, type PendingAction } from "../../lib/automations";
import { errorKeyForResult } from "../../lib/errors";

type Filter = "pending" | "all";

function formatValue(value: unknown): string {
  if (Array.isArray(value)) return value.join(" · ");
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

function ActionCard({ action, onDecided }: { action: PendingAction; onDecided: (a: PendingAction) => void }) {
  const { t, formatDateTime } = useLocale();
  const { showToast } = useToast();
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState("");

  async function decide(decision: "approve" | "reject") {
    setBusy(decision);
    setError("");
    const result = await api<PendingAction>(`/api/actions/${action.id}/${decision}`, post());
    setBusy(null);
    if (!result.ok) { setError(t(errorKeyForResult(result))); return; }
    showToast(t(decision === "approve" ? "approvals.toast.approved" : "approvals.toast.rejected"), "success");
    onDecided({ ...action, ...result.data, automation_name: action.automation_name });
  }

  const p = action.payload;
  const statusTone = action.status === "pending" ? "badge-review" : action.status === "approved" ? "badge-ok" : "bg-slate-100 text-slate-700";
  return (
    <li className="card space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-0.5">
          <h2 className="font-semibold text-slate-950">{p.label}</h2>
          <p className="text-sm text-slate-600">
            <Link href={`/automations/${action.automation_id}`} className="link">{t("approvals.from", { name: action.automation_name ?? `#${action.automation_id}` })}</Link>
            {action.created_at && <> · {formatDateTime(action.created_at)}</>}
          </p>
        </div>
        <span className={`badge ${statusTone}`}>{t(`approvals.${action.status}`)}</span>
      </div>

      {action.type === "send_email" && p.subject !== undefined && (
        <DraftView draft={{ subject: p.subject ?? "", body: p.body ?? "", language: "auto" }} to={p.to ?? null} />
      )}
      {action.type === "update_record" && (
        <div className="space-y-2">
          {p.target && <p className="text-sm text-slate-700"><span className="font-semibold">{t("result.target")}</span> — {t(`result.target.${p.target}`)}</p>}
          <h3 className="text-sm font-semibold text-slate-900">{t("approvals.values")}</h3>
          <dl className="divide-y divide-slate-200 rounded-xl border border-slate-200 text-sm">
            {Object.entries(p.values ?? {}).map(([key, value]) => (
              <div key={key} className="flex flex-col gap-0.5 px-4 py-2 sm:flex-row sm:gap-4">
                <dt className="font-medium text-slate-700 sm:w-48 sm:shrink-0">{p.labels?.[key] ?? key}</dt>
                <dd className="break-words text-slate-900" dir="auto">{formatValue(value)}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      {action.status === "approved" && action.execution === "manual_required" && (
        <p className="alert-warning flex items-start gap-2 text-sm"><Icon name="info" className="mt-0.5 h-4 w-4" />{t("approvals.manual")}</p>
      )}
      {error && <p role="alert" className="field-error">{error}</p>}
      {action.status === "pending" && (
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => decide("approve")} disabled={busy !== null} aria-busy={busy === "approve"} className="btn-primary inline-flex items-center gap-2"><Icon name="check" />{t("approvals.approve")}</button>
          <button type="button" onClick={() => decide("reject")} disabled={busy !== null} aria-busy={busy === "reject"} className="btn-secondary">{t("approvals.reject")}</button>
        </div>
      )}
    </li>
  );
}

export default function ApprovalsPage() {
  const { t } = useLocale();
  const [filter, setFilter] = useState<Filter>("pending");
  const [actions, setActions] = useState<PendingAction[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    setActions(null);
    const result = await api<PendingAction[]>(`/api/actions?status=${filter}`);
    if (!result.ok) { setError(result.status === 0 || result.status >= 500 ? t("approvals.error") : t(errorKeyForResult(result))); return; }
    setActions(result.data);
  }, [filter, t]);

  useEffect(() => { load(); }, [load]);

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title={t("approvals.title")} intro={t("approvals.intro")} />
      <fieldset className="flex flex-wrap items-center gap-2">
        <legend className="sr-only">{t("approvals.filter")}</legend>
        {(["pending", "all"] as Filter[]).map((f) => (
          <label key={f} className={`inline-flex min-h-11 cursor-pointer items-center rounded-full border px-4 text-sm font-medium has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-blue-700 ${filter === f ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white text-slate-800"}`}>
            <input type="radio" name="filter" value={f} checked={filter === f} onChange={() => setFilter(f)} className="sr-only" />
            {t(`approvals.filter.${f}`)}
          </label>
        ))}
      </fieldset>
      {error ? <ErrorState message={error} onRetry={load} /> : actions === null ? <Loader /> : actions.length === 0 ? (
        <EmptyState title={filter === "pending" ? t("approvals.empty") : t("approvals.emptyAll")} />
      ) : (
        <ul className="space-y-4">
          {actions.map((action) => (
            <ActionCard key={action.id} action={action} onDecided={(next) => setActions((list) => (list ?? []).map((a) => (a.id === next.id ? next : a)))} />
          ))}
        </ul>
      )}
    </div>
  );
}
