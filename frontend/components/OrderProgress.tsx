"use client";

import { FormEvent, useEffect, useState } from "react";
import { useLocale } from "../context/LocaleContext";
import { useToast } from "../context/ToastContext";
import { api } from "../lib/automations";
import { DOSSIER_STATUSES, FINAL_STATUSES, patch, type Dossier, type DossierStatus } from "../lib/dossiers";
import { errorKeyForResult } from "../lib/errors";
import { Icon } from "./ui";

type Props = { dossier: Dossier; onChange: (next: Dossier) => void; reload: () => Promise<void> };

/**
 * Progress of an export order. The status is always chosen by the user: the suggestion and the
 * "waiting for the customer" hint only offer a one-click change, they never apply it themselves.
 */
export function OrderProgress({ dossier, onChange, reload }: Props) {
  const { t, locale, formatDateTime } = useLocale();
  const { showToast } = useToast();
  const [status, setStatus] = useState<DossierStatus>(dossier.status);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const readOnly = Boolean(dossier.archived_at);
  const follow = dossier.follow_ups ?? { pending: 0, to_send: 0, done: 0, last_done_at: null };
  const showWaiting = Boolean(follow.last_done_at) && dossier.status !== "waiting_customer" && !FINAL_STATUSES.includes(dossier.status);

  useEffect(() => { setStatus(dossier.status); }, [dossier.status]);

  async function save(next: DossierStatus) {
    if (busy || next === dossier.status) return;
    setBusy(true);
    setError("");
    const result = await api<Dossier>(`/api/dossiers/${dossier.id}`, patch({ version: dossier.version, status: next }), locale);
    setBusy(false);
    if (!result.ok) {
      setError(t(errorKeyForResult(result)));
      if (result.code === "stale_version") await reload();
      return;
    }
    onChange(result.data);
    showToast(t("orders.progress.saved"), "success");
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void save(status);
  }

  return (
    <section aria-labelledby="progress-title" className="card space-y-4">
      <div>
        <h2 id="progress-title" className="text-lg font-semibold text-slate-950">{t("orders.progress.title")}</h2>
        <p className="mt-1 text-sm text-slate-600">{t("orders.progress.intro")}</p>
      </div>
      {!readOnly && (
        <form onSubmit={submit} className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="w-full sm:w-72">
            <label htmlFor="progress-status" className="field-label">{t("orders.progress.label")}</label>
            <select id="progress-status" className="input" value={status} disabled={busy} onChange={(e) => setStatus(e.target.value as DossierStatus)} aria-describedby={error ? "progress-error" : undefined}>
              {DOSSIER_STATUSES.map((s) => <option key={s} value={s}>{t(`dossiers.status.${s}`)}</option>)}
            </select>
          </div>
          <button type="submit" className="btn-secondary" disabled={busy || status === dossier.status} aria-busy={busy}>
            {busy ? t("orders.progress.saving") : t("orders.progress.save")}
          </button>
        </form>
      )}
      {error && <p id="progress-error" role="alert" className="field-error">{error}</p>}
      {!readOnly && dossier.suggested_status && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-sky-200 bg-sky-50 p-3 text-sm text-sky-950">
          <Icon name="info" className="h-4 w-4 shrink-0" />
          <p className="min-w-0 flex-1">{t(`orders.progress.suggest.${dossier.suggested_status}`)}</p>
          <button type="button" className="btn-secondary" disabled={busy} onClick={() => save(dossier.suggested_status as DossierStatus)}>{t("orders.progress.apply")}</button>
        </div>
      )}
      {!readOnly && showWaiting && follow.last_done_at && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-violet-200 bg-violet-50 p-3 text-sm text-violet-950">
          <Icon name="info" className="h-4 w-4 shrink-0" />
          <p className="min-w-0 flex-1">{t("orders.progress.waitingHint", { date: formatDateTime(follow.last_done_at) })}</p>
          <button type="button" className="btn-secondary" disabled={busy} onClick={() => save("waiting_customer")}>{t("orders.progress.setWaiting")}</button>
        </div>
      )}
      <div className="border-t border-slate-200 pt-4">
        <h3 className="text-sm font-semibold text-slate-900">{t("orders.followups.title")}</h3>
        {follow.pending + follow.to_send + follow.done === 0 ? (
          <p className="mt-1 text-sm text-slate-600">{t("orders.followups.none")}</p>
        ) : (
          <ul className="mt-2 flex flex-wrap gap-2 text-sm">
            <li className="badge badge-review">{t("orders.followups.pending", { count: follow.pending })}</li>
            <li className="badge bg-indigo-100 text-indigo-900">{t("orders.followups.toSend", { count: follow.to_send })}</li>
            <li className="badge badge-ok">{t("orders.followups.done", { count: follow.done })}</li>
          </ul>
        )}
        {follow.last_done_at && <p className="mt-2 text-sm text-slate-700">{t("orders.followups.last", { date: formatDateTime(follow.last_done_at) })}</p>}
        <p className="mt-2 text-xs text-slate-600">{t("orders.followups.note")}</p>
      </div>
    </section>
  );
}
