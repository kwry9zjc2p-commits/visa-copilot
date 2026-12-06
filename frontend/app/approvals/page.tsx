"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { ActionStateBadge } from "../../components/DossierBits";
import { Loader } from "../../components/Loader";
import { DraftView } from "../../components/RunResult";
import { EmptyState, ErrorState, Icon, PageHeader } from "../../components/ui";
import { useLocale } from "../../context/LocaleContext";
import { useToast } from "../../context/ToastContext";
import { actionState, api, post, type PendingAction } from "../../lib/automations";
import { downloadDraft, patch } from "../../lib/dossiers";
import { errorKeyForResult, reasonKey } from "../../lib/errors";

type Filter = "pending" | "todo" | "done" | "rejected" | "all";
const FILTERS: Filter[] = ["pending", "todo", "done", "rejected", "all"];
const STATE_ORDER = ["to_validate", "approved_todo", "done_manually", "rejected"] as const;
const EMPTY_KEY: Record<Filter, string> = {
  pending: "approvals.empty", todo: "approvals.emptyTodo", done: "approvals.emptyDone", rejected: "approvals.emptyRejected", all: "approvals.emptyAll",
};

function formatValue(value: unknown): string {
  if (Array.isArray(value)) return value.join(" · ");
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

function EditDraft({ action, onSaved, onCancel }: { action: PendingAction; onSaved: (a: PendingAction) => void; onCancel: () => void }) {
  const { t } = useLocale();
  const { showToast } = useToast();
  const [to, setTo] = useState(action.payload.to ?? "");
  const [subject, setSubject] = useState(action.payload.subject ?? "");
  const [body, setBody] = useState(action.payload.body ?? "");
  const [error, setError] = useState<{ field?: string; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const result = await api<PendingAction>(`/api/actions/${action.id}`, patch({ to, subject, body }));
    setBusy(false);
    if (!result.ok) {
      const reason = reasonKey(result.reason);
      setError({ field: result.field, text: reason ? t(reason) : t(errorKeyForResult(result)) });
      return;
    }
    showToast(t("approvals.edit.saved"), "success");
    onSaved(result.data);
  }

  const err = (field: string) => (error?.field === field ? error.text : "");
  return (
    <form onSubmit={save} noValidate className="space-y-3 rounded-xl border border-slate-200 p-4">
      {error && !error.field && <p role="alert" className="field-error">{error.text}</p>}
      {([["to", to, setTo], ["subject", subject, setSubject]] as const).map(([name, value, set]) => (
        <div key={name}>
          <label htmlFor={`edit-${action.id}-${name}`} className="field-label">{t(`approvals.edit.${name}`)}</label>
          <input id={`edit-${action.id}-${name}`} className="input" dir={name === "to" ? "ltr" : "auto"} maxLength={name === "to" ? 200 : 300} value={value} aria-invalid={Boolean(err(name))} onChange={(e) => set(e.target.value)} />
          {err(name) && <p role="alert" className="field-error">{err(name)}</p>}
        </div>
      ))}
      <div>
        <label htmlFor={`edit-${action.id}-body`} className="field-label">{t("approvals.edit.body")}</label>
        <textarea id={`edit-${action.id}-body`} rows={10} className="input" dir="auto" maxLength={10000} value={body} aria-invalid={Boolean(err("body"))} onChange={(e) => setBody(e.target.value)} />
        {err("body") && <p role="alert" className="field-error">{err("body")}</p>}
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="submit" className="btn-primary" disabled={busy} aria-busy={busy}>{t("approvals.edit.save")}</button>
        <button type="button" className="btn-secondary" disabled={busy} onClick={onCancel}>{t("common.cancel")}</button>
      </div>
    </form>
  );
}

function ActionCard({ action, onChanged }: { action: PendingAction; onChanged: (a: PendingAction) => void }) {
  const { t, formatDateTime } = useLocale();
  const { showToast } = useToast();
  const [busy, setBusy] = useState<"approve" | "reject" | "complete" | null>(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [confirmDone, setConfirmDone] = useState(false);
  const [confirmDecision, setConfirmDecision] = useState<"approve" | "reject" | null>(null);

  async function act(kind: "approve" | "reject" | "complete") {
    setBusy(kind);
    setError("");
    const result = await api<PendingAction>(`/api/actions/${action.id}/${kind}`, post());
    setBusy(null);
    if (!result.ok) { setError(t(errorKeyForResult(result))); return; }
    setConfirmDone(false);
    setConfirmDecision(null);
    showToast(t(kind === "approve" ? "approvals.toast.approved" : kind === "reject" ? "approvals.toast.rejected" : "approvals.toast.done"), "success");
    onChanged(result.data);
  }

  const p = action.payload;
  const state = actionState(action);
  const title = p.kind ? t(`dossiers.drafts.kind.${p.kind}`) : p.label;
  return (
    <li className="card space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-0.5">
          <h2 className="font-semibold text-slate-950">{title}</h2>
          <p className="text-sm text-slate-600">
            {action.dossier_id ? (
              <Link href={`/dossiers/${action.dossier_id}`} className="link inline-flex min-h-11 items-center">{t("approvals.dossier", { ref: action.dossier_reference ?? `#${action.dossier_id}` })}</Link>
            ) : action.automation_id ? (
              <Link href={`/automations/${action.automation_id}`} className="link inline-flex min-h-11 items-center">{t("approvals.from", { name: action.automation_name ?? `#${action.automation_id}` })}</Link>
            ) : null}
            {action.created_at && <> · {formatDateTime(action.created_at)}</>}
          </p>
        </div>
        <ActionStateBadge state={state} />
      </div>

      {action.dossier_outdated && state === "to_validate" && (
        <p className="alert-warning flex items-start gap-2 text-sm"><Icon name="alert" className="mt-0.5 h-4 w-4" />{t("approvals.outdated")}</p>
      )}

      {action.type === "send_email" && p.subject !== undefined && (editing ? (
        <EditDraft action={action} onCancel={() => setEditing(false)} onSaved={(next) => { setEditing(false); onChanged(next); }} />
      ) : (
        <DraftView draft={{ subject: p.subject ?? "", body: p.body ?? "", language: p.language ?? "auto" }} to={p.to ?? null} />
      ))}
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

      {state === "approved_todo" && (
        <p className="alert-warning flex items-start gap-2 text-sm"><Icon name="info" className="mt-0.5 h-4 w-4" />{t("approvals.manual")}</p>
      )}
      {state === "done_manually" && action.done_at && (
        <p className="alert-success text-sm">{action.done_by ? t("approvals.doneBy", { date: formatDateTime(action.done_at), who: action.done_by }) : t("approvals.doneAt", { date: formatDateTime(action.done_at) })}</p>
      )}
      {error && <p role="alert" className="field-error">{error}</p>}

      {!editing && (
        <div className="flex flex-wrap gap-2">
          {state === "to_validate" && (
            <>
              <button type="button" onClick={() => setConfirmDecision("approve")} disabled={busy !== null || confirmDecision !== null} className="btn-primary"><Icon name="check" />{t("approvals.approve")}</button>
              <button type="button" onClick={() => setConfirmDecision("reject")} disabled={busy !== null || confirmDecision !== null} className="btn-secondary">{t("approvals.reject")}</button>
              {action.type === "send_email" && <button type="button" onClick={() => setEditing(true)} disabled={busy !== null || confirmDecision !== null} className="btn-secondary">{t("approvals.edit")}</button>}
            </>
          )}
          {state === "approved_todo" && !confirmDone && (
            <button type="button" onClick={() => setConfirmDone(true)} className="btn-primary"><Icon name="check" />{t("approvals.markDone")}</button>
          )}
          {action.type === "send_email" && p.subject !== undefined && (
            <button type="button" className="btn-secondary" onClick={() => downloadDraft({ to: p.to, subject: p.subject ?? "", body: p.body ?? "" }, `brouillon-${action.id}.txt`)}>{t("dossiers.drafts.download")}</button>
          )}
        </div>
      )}
      {confirmDecision && state === "to_validate" && (
        <div role="group" aria-labelledby={`decide-${action.id}`} className="space-y-3 rounded-xl border border-slate-300 bg-slate-50 p-4">
          <p id={`decide-${action.id}`} className="text-sm font-medium text-slate-900">
            {t(confirmDecision === "approve" ? "approvals.approve.confirm" : "approvals.reject.confirm")}
          </p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={confirmDecision === "approve" ? "btn-primary" : "btn-danger"} disabled={busy !== null} aria-busy={busy === confirmDecision} onClick={() => act(confirmDecision)}>
              {busy === confirmDecision ? t("approvals.processing") : t(confirmDecision === "approve" ? "approvals.approve.yes" : "approvals.reject.yes")}
            </button>
            <button type="button" className="btn-secondary" disabled={busy !== null} onClick={() => setConfirmDecision(null)}>{t("common.cancel")}</button>
          </div>
        </div>
      )}
      {confirmDone && (
        <div role="group" aria-labelledby={`done-${action.id}`} className="space-y-3 rounded-xl border border-slate-300 bg-slate-50 p-4">
          <p id={`done-${action.id}`} className="text-sm font-medium text-slate-900">{t("approvals.markDone.confirm")}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-primary" disabled={busy !== null} aria-busy={busy === "complete"} onClick={() => act("complete")}>{busy === "complete" ? t("approvals.processing") : t("approvals.markDone.yes")}</button>
            <button type="button" className="btn-secondary" disabled={busy !== null} onClick={() => setConfirmDone(false)}>{t("common.cancel")}</button>
          </div>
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

  const requestId = useRef(0);
  const load = useCallback(async () => {
    const current = ++requestId.current;
    setError("");
    setActions(null);
    const result = await api<PendingAction[]>(`/api/actions?status=${filter}`);
    // Ignore an older response that arrives after the user switched tabs.
    if (current !== requestId.current) return;
    if (!result.ok) { setError(result.status === 0 || result.status >= 500 ? t("approvals.error") : t(errorKeyForResult(result))); return; }
    setActions(result.data);
  }, [filter, t]);

  useEffect(() => {
    // Deep link from the dashboard (?filter=todo). Read once, without useSearchParams, so the page stays static.
    const requested = new URLSearchParams(window.location.search).get("filter");
    if (requested && (FILTERS as string[]).includes(requested)) setFilter(requested as Filter);
  }, []);

  useEffect(() => { load(); }, [load]);

  const replace = (next: PendingAction) => setActions((list) => (list ?? []).map((a) => (a.id === next.id ? { ...next, automation_name: next.automation_name ?? a.automation_name } : a)));
  const groups = filter === "all" && actions
    ? STATE_ORDER.map((state) => ({ state, items: actions.filter((a) => actionState(a) === state) })).filter((g) => g.items.length > 0)
    : null;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title={t("approvals.title")} intro={t("approvals.intro")} />
      <fieldset className="flex flex-wrap items-center gap-2">
        <legend className="sr-only">{t("approvals.filter")}</legend>
        {FILTERS.map((f) => (
          <label key={f} className={`inline-flex min-h-11 cursor-pointer items-center rounded-full border px-4 text-sm font-medium has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-blue-700 ${filter === f ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white text-slate-800"}`}>
            <input type="radio" name="filter" value={f} checked={filter === f} onChange={() => setFilter(f)} className="sr-only" />
            {t(`approvals.filter.${f}`)}
          </label>
        ))}
      </fieldset>
      {error ? <ErrorState message={error} onRetry={load} /> : actions === null ? <Loader /> : actions.length === 0 ? (
        <EmptyState title={t(EMPTY_KEY[filter])} />
      ) : (
        groups ? (
          <div className="space-y-8">
            {groups.map((group) => (
              <section key={group.state} aria-labelledby={`group-${group.state}`} className="space-y-3">
                <h2 id={`group-${group.state}`} className="flex items-center gap-2 text-base font-semibold text-slate-950">
                  {t(`approvals.state.${group.state}`)} <span className="text-sm font-normal text-slate-600">({group.items.length})</span>
                </h2>
                <ul className="space-y-4">{group.items.map((action) => <ActionCard key={action.id} action={action} onChanged={replace} />)}</ul>
              </section>
            ))}
          </div>
        ) : (
          <ul className="space-y-4">{actions.map((action) => <ActionCard key={action.id} action={action} onChanged={replace} />)}</ul>
        )
      )}
    </div>
  );
}
