"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { ActionStateBadge, AnalysisBadge, CheckBadge, DossierStatusBadge, SourceBadge } from "../../../components/DossierBits";
import { DossierForm, changedFields, initialValues, itemsChanged, itemsPayload, type FormError } from "../../../components/DossierForm";
import { FileUpload } from "../../../components/FileUpload";
import { Loader } from "../../../components/Loader";
import { OrderProgress } from "../../../components/OrderProgress";
import { PasteOrderText } from "../../../components/PasteOrderText";
import { DraftView } from "../../../components/RunResult";
import { ErrorState, Icon } from "../../../components/ui";
import { useLocale } from "../../../context/LocaleContext";
import { useToast } from "../../../context/ToastContext";
import { actionState, api, post, type DocumentSummary, type PendingAction } from "../../../lib/automations";
import {
  CHECK_STATUSES, EXPORT_DOCUMENT_TYPES, FIELD_KEYS, del, downloadDraft, formatDecimal, patch,
  type CheckStatus, type Dossier, type Draft, type FieldKey,
} from "../../../lib/dossiers";
import { errorKeyForResult } from "../../../lib/errors";
import { intlLocale, type Locale } from "../../../lib/i18n";

type Translate = (key: string, vars?: Record<string, string | number>) => string;
type Update = (next: Dossier) => void;
type Fail = { status: number; code?: string; field?: string; reason?: string };

function Section({ id, title, intro, children, actions }: { id: string; title: string; intro?: string; children: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <section aria-labelledby={`${id}-title`} className="card space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-1">
          <h2 id={`${id}-title`} className="text-lg font-semibold text-slate-950">{title}</h2>
          {intro && <p className="max-w-2xl text-sm leading-relaxed text-slate-600">{intro}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  );
}

function displayValue(key: FieldKey, value: string | null, locale: Locale, formatDate: (v: string) => string): string {
  if (!value) return "";
  if (key === "total_amount") return formatDecimal(value, intlLocale[locale]);
  if (key === "order_date" || key === "requested_date") return formatDate(value);
  return value;
}

/* ------------------------------------------------------------------ Information */
function InfoSection({ dossier, onChange, reload, t }: { dossier: Dossier; onChange: Update; reload: () => Promise<void>; t: Translate }) {
  const { locale, formatDate } = useLocale();
  const { showToast } = useToast();
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<FormError | null>(null);
  const [notice, setNotice] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);
  const [pasting, setPasting] = useState(false);
  const readOnly = Boolean(dossier.archived_at);
  const docName = (id?: string | null) => dossier.documents.find((d) => d.id === id)?.filename;

  async function confirm(fields: string[]) {
    setConfirming(fields.join(","));
    const result = await api<Dossier>(`/api/dossiers/${dossier.id}/confirm`, post({ version: dossier.version, fields }), locale);
    setConfirming(null);
    if (!result.ok) {
      if (result.code === "stale_version") { await reload(); setNotice(t("dossiers.info.stale")); return; }
      showToast(t(errorKeyForResult(result)), "error");
      return;
    }
    onChange(result.data);
    showToast(t("dossiers.info.confirmed"), "success");
  }

  const reviewable = dossier.fields_to_review.filter((key) => key === "items" ? dossier.items.length > 0 : Boolean(dossier.fields[key as FieldKey]));

  if (editing) {
    return (
      <Section id="info" title={t("dossiers.info.title")}>
        <DossierForm
          initial={initialValues(dossier.fields, dossier.items, dossier.kind, dossier.status)}
          documents={dossier.documents}
          submitLabel={t("dossiers.info.save")}
          busyLabel={t("dossiers.info.saving")}
          error={error}
          onCancel={() => { setEditing(false); setError(null); }}
          onSubmit={async (values) => {
            setError(null);
            const body: Record<string, unknown> = {
              version: dossier.version,
              fields: changedFields(values, dossier.fields),
              document_sources: Object.fromEntries(Object.entries(values.document_sources).filter(([, v]) => v)),
            };
            if (values.kind !== dossier.kind) body.kind = values.kind;
            if (values.status !== dossier.status) body.status = values.status;
            if (itemsChanged(values, dossier.items)) body.items = itemsPayload(values.items);
            const result = await api<Dossier>(`/api/dossiers/${dossier.id}`, patch(body), locale);
            if (!result.ok) {
              if (result.code === "stale_version") { await reload(); setEditing(false); setNotice(t("dossiers.info.stale")); return; }
              setError(result);
              return;
            }
            onChange(result.data);
            setEditing(false);
            setNotice("");
            showToast(t("dossiers.info.saved"), "success");
          }}
        />
      </Section>
    );
  }

  return (
    <Section
      id="info"
      title={t("dossiers.info.title")}
      actions={!readOnly && (
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-secondary" aria-expanded={pasting} aria-controls="paste-order" onClick={() => setPasting((v) => !v)}>
            {pasting ? t("orders.paste.close") : t("orders.paste.toggle")}
          </button>
          <button type="button" className="btn-secondary" onClick={() => setEditing(true)}>{t("dossiers.info.edit")}</button>
        </div>
      )}
    >
      {!readOnly && pasting && (
        <div id="paste-order" className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <PasteOrderText dossierId={dossier.id} onDone={(result) => onChange(result.dossier)} />
        </div>
      )}
      {notice && <p role="status" className="alert-warning text-sm">{notice}</p>}
      {!readOnly && reviewable.length > 1 && (
        <button type="button" className="btn-secondary text-sm" disabled={confirming !== null} onClick={() => confirm(reviewable)}>
          <Icon name="check" />{t("dossiers.info.confirmAll")}
        </button>
      )}
      <dl className="divide-y divide-slate-200 rounded-xl border border-slate-200 text-sm">
        {FIELD_KEYS.map((key) => {
          const meta = dossier.field_meta[key];
          const value = dossier.fields[key];
          const review = Boolean(meta?.needs_review || meta?.candidates?.length);
          const canConfirm = !readOnly && Boolean(value) && meta?.source === "text" && (!meta.confirmed || review);
          return (
            <div key={key} className={`flex flex-col gap-1 px-4 py-3 sm:flex-row sm:gap-4 ${review ? "bg-amber-50/60" : ""}`}>
              <dt className="font-medium text-slate-700 sm:w-48 sm:shrink-0">{t(`dossiers.field.${key}`)}</dt>
              <dd className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  {value ? (
                    <span className="whitespace-pre-wrap break-words text-slate-900" dir="auto">
                      {displayValue(key, value, locale, formatDate)}{key === "total_amount" && dossier.fields.currency ? ` ${dossier.fields.currency}` : ""}
                    </span>
                  ) : <span className="text-slate-500">{t("dossiers.field.none")}</span>}
                  <SourceBadge meta={meta} documentName={docName(meta?.document_id)} />
                </div>
                {meta?.reason && <p className="text-amber-900">{t(`dossiers.source.reason.${meta.reason}`)}</p>}
                {meta?.candidates && meta.candidates.length > 0 && (
                  <p className="text-amber-900" dir="auto">{t("dossiers.source.candidates", { values: meta.candidates.join(" · ") })}</p>
                )}
                {canConfirm && (
                  <button type="button" className="link inline-flex min-h-11 items-center text-sm" disabled={confirming !== null} onClick={() => confirm([key])}>{t("dossiers.info.confirm")}</button>
                )}
              </dd>
            </div>
          );
        })}
      </dl>

      <div className="space-y-2">
        <h3 className="font-semibold text-slate-950">{t("dossiers.items.title")}</h3>
        {dossier.items.length === 0 ? <p className="text-sm text-slate-600">{t("dossiers.items.empty")}</p> : (
          <>
            {dossier.items.some((i) => i.needs_review) && (
              <div className="alert-warning flex flex-wrap items-center justify-between gap-2 text-sm">
                <span>{t("dossiers.items.review")}</span>
                {!readOnly && <button type="button" className="link inline-flex min-h-11 items-center" disabled={confirming !== null} onClick={() => confirm(["items"])}>{t("dossiers.info.confirm")}</button>}
              </div>
            )}
            <div className="overflow-x-auto rounded-xl border border-slate-200">
              <table className="w-full text-start text-sm">
                <thead className="bg-slate-50 text-slate-700">
                  <tr>
                    <th scope="col" className="px-3 py-2 text-start">{t("dossiers.items.product")}</th>
                    <th scope="col" className="px-3 py-2 text-start">{t("dossiers.items.quantity")}</th>
                    <th scope="col" className="px-3 py-2 text-start">{t("dossiers.items.unit")}</th>
                    <th scope="col" className="px-3 py-2 text-start">{t("dossiers.items.unitPrice")}</th>
                    <th scope="col" className="px-3 py-2 text-start"><span className="sr-only">{t("dossiers.source.manual")}</span></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {dossier.items.map((item, index) => (
                    <tr key={index}>
                      <td className="px-3 py-2" dir="auto">{item.product}</td>
                      <td className="px-3 py-2">{item.quantity ? formatDecimal(item.quantity, intlLocale[locale]) : "—"}</td>
                      <td className="px-3 py-2" dir="auto">{item.unit ?? "—"}</td>
                      <td className="px-3 py-2">{item.unit_price ? formatDecimal(item.unit_price, intlLocale[locale]) : <span className="text-slate-500">{t("dossiers.items.noPrice")}</span>}</td>
                      <td className="px-3 py-2"><SourceBadge meta={{ source: item.source, confirmed: !item.needs_review, needs_review: item.needs_review }} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </Section>
  );
}

/* ------------------------------------------------------------------ Checklist */
function ChecklistSection({ dossier, onChange, t }: { dossier: Dossier; onChange: Update; t: Translate }) {
  const { locale } = useLocale();
  const { showToast } = useToast();
  const [label, setLabel] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const readOnly = Boolean(dossier.archived_at);

  async function run(path: string, init: RequestInit): Promise<boolean> {
    setBusy(true);
    const result = await api<Dossier>(path, init, locale);
    setBusy(false);
    if (!result.ok) { showToast(t(errorKeyForResult(result)), "error"); return false; }
    onChange(result.data);
    return true;
  }

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!label.trim()) { setError(t("errors.reason.required")); return; }
    setError("");
    if (await run(`/api/dossiers/${dossier.id}/checklist`, post({ label, status: "missing" }))) setLabel("");
  }

  const count = (s: CheckStatus) => dossier.checklist.filter((i) => i.status === s).length;
  const base = `/api/dossiers/${dossier.id}/checklist`;
  return (
    <Section
      id="checklist"
      title={t("dossiers.checklist.title")}
      intro={t("dossiers.checklist.intro")}
      actions={!readOnly && (
        <button type="button" className="btn-secondary text-sm" disabled={busy} onClick={() => run(`${base}/preset`, post({ doc_types: EXPORT_DOCUMENT_TYPES.slice(0, 4) }))}>
          <Icon name="plus" />{t("dossiers.checklist.preset")}
        </button>
      )}
    >
      {dossier.checklist.length === 0 ? <p className="text-sm text-slate-600">{t("dossiers.checklist.empty")}</p> : (
        <>
          <p className="text-sm text-slate-700">{t("dossiers.checklist.summary", { present: count("present"), missing: count("missing"), toConfirm: count("to_confirm") })}</p>
          <ul className="divide-y divide-slate-200 rounded-xl border border-slate-200">
            {dossier.checklist.map((item) => (
              <li key={item.id} className="flex flex-col gap-2 p-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0 space-y-1">
                  <p className="font-medium text-slate-900" dir="auto">{item.label}</p>
                  <div className="flex flex-wrap items-center gap-1">
                    <CheckBadge status={item.status} />
                    {item.source === "text" && <span className="badge bg-slate-100 text-slate-700">{t("dossiers.checklist.source.text")}</span>}
                  </div>
                </div>
                {!readOnly && (
                  <div className="flex flex-wrap items-center gap-2">
                    <label className="sr-only" htmlFor={`check-${item.id}`}>{t("dossiers.checklist.status", { label: item.label })}</label>
                    <select id={`check-${item.id}`} className="input min-h-10 w-auto py-1.5 text-sm" value={item.status} disabled={busy} onChange={(e) => run(`${base}/${item.id}`, patch({ status: e.target.value }))}>
                      {CHECK_STATUSES.map((s) => <option key={s} value={s}>{t(`dossiers.checklist.status.${s}`)}</option>)}
                    </select>
                    {dossier.documents.length > 0 && (
                      <>
                        <label className="sr-only" htmlFor={`check-doc-${item.id}`}>{t("dossiers.checklist.document", { label: item.label })}</label>
                        <select
                          id={`check-doc-${item.id}`}
                          className="input min-h-10 w-auto max-w-48 py-1.5 text-sm"
                          value={item.document_id ?? ""}
                          disabled={busy}
                          onChange={(e) => run(`${base}/${item.id}`, patch(e.target.value ? { document_id: e.target.value } : { clear_document: true }))}
                        >
                          <option value="">{t("dossiers.checklist.document.none")}</option>
                          {dossier.documents.map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
                        </select>
                      </>
                    )}
                    <button type="button" className="btn-ghost-danger" disabled={busy} aria-label={t("dossiers.checklist.remove", { label: item.label })} onClick={() => run(`${base}/${item.id}`, del())}>
                      <Icon name="trash" />
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {!readOnly && (
        <form onSubmit={add} noValidate className="flex flex-col gap-2 sm:flex-row sm:items-start">
          <div className="flex-1">
            <label htmlFor="checklist-label" className="sr-only">{t("dossiers.checklist.label")}</label>
            <input id="checklist-label" className="input" dir="auto" maxLength={200} placeholder={t("dossiers.checklist.label")} value={label} aria-invalid={Boolean(error)} aria-describedby={error ? "checklist-error" : undefined} onChange={(e) => { setLabel(e.target.value); setError(""); }} />
            {error && <p id="checklist-error" role="alert" className="field-error">{error}</p>}
          </div>
          <button type="submit" className="btn-secondary" disabled={busy}><Icon name="plus" />{t("dossiers.checklist.add")}</button>
        </form>
      )}
    </Section>
  );
}

/* ------------------------------------------------------------------ Documents */
function DocumentsSection({ dossier, onChange, t }: { dossier: Dossier; onChange: Update; t: Translate }) {
  const { locale, formatFileSize, formatDateTime } = useLocale();
  const { showToast } = useToast();
  const [library, setLibrary] = useState<DocumentSummary[] | null>(null);
  const [selected, setSelected] = useState("");
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const readOnly = Boolean(dossier.archived_at);

  const loadLibrary = useCallback(async () => {
    const result = await api<DocumentSummary[]>("/api/documents/");
    setLibrary(result.ok ? result.data : null);
  }, []);
  useEffect(() => { if (!readOnly) void loadLibrary(); }, [loadLibrary, readOnly]);

  async function attach(documentId: string) {
    setBusy(true);
    const result = await api<Dossier>(`/api/dossiers/${dossier.id}/documents`, post({ document_id: documentId }), locale);
    setBusy(false);
    if (!result.ok) { showToast(t(errorKeyForResult(result)), "error"); return; }
    onChange(result.data);
    setSelected("");
    showToast(t("dossiers.documents.attached"), "success");
    void loadLibrary();
  }

  /** After an analysis attempt, refresh the dossier so the analysis status shown is the stored one. */
  async function refreshStatuses() {
    const result = await api<Dossier>(`/api/dossiers/${dossier.id}`, {}, locale);
    if (result.ok) onChange(result.data);
  }

  async function detach(documentId: string) {
    setBusy(true);
    const result = await api<Dossier>(`/api/dossiers/${dossier.id}/documents/${encodeURIComponent(documentId)}`, del(), locale);
    setBusy(false);
    if (!result.ok) { showToast(t(errorKeyForResult(result)), "error"); return; }
    onChange(result.data);
    setConfirmId(null);
    showToast(t("dossiers.documents.detached"), "success");
  }

  const linked = new Set(dossier.documents.map((d) => d.id));
  const available = (library ?? []).filter((d) => !linked.has(d.id));
  return (
    <Section id="documents" title={t("dossiers.documents.title")} intro={t("dossiers.documents.intro")}>
      {dossier.documents.length === 0 ? <p className="text-sm text-slate-600">{t("dossiers.documents.empty")}</p> : (
        <ul className="divide-y divide-slate-200 rounded-xl border border-slate-200">
          {dossier.documents.map((doc) => (
            <li key={doc.id} className="space-y-2 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="break-all font-medium text-slate-900" dir="auto">{doc.filename}</p>
                  <p className="text-sm text-slate-600">
                    {doc.mime_type.split("/")[1]?.toUpperCase()} · {formatFileSize(doc.size)}
                    {doc.added_at && <> · {t("dossiers.documents.added", { date: formatDateTime(doc.added_at) })}</>}
                  </p>
                  <div className="mt-1"><AnalysisBadge status={doc.analysis_status} /></div>
                </div>
                {!readOnly && confirmId !== doc.id && (
                  <button type="button" className="btn-ghost-danger" aria-label={t("dossiers.documents.detach.aria", { name: doc.filename })} onClick={() => setConfirmId(doc.id)}>
                    {t("dossiers.documents.detach")}
                  </button>
                )}
              </div>
              {confirmId === doc.id && (
                <div role="group" aria-labelledby={`detach-${doc.id}`} className="space-y-2 rounded-xl border border-red-200 bg-red-50 p-3">
                  <p id={`detach-${doc.id}`} className="text-sm font-medium text-red-950">{t("dossiers.documents.detach.confirm", { name: doc.filename })}</p>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className="btn-danger" disabled={busy} onClick={() => detach(doc.id)}>{t("dossiers.documents.detach.yes")}</button>
                    <button type="button" className="btn-secondary" disabled={busy} onClick={() => setConfirmId(null)}>{t("common.cancel")}</button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {!readOnly && (
        <div className="space-y-4 border-t border-slate-200 pt-4">
          {library && library.length > 0 && (
            <div className="space-y-1.5">
              <label htmlFor="attach-existing" className="field-label">{t("dossiers.documents.attachExisting")}</label>
              {available.length === 0 ? <p className="text-sm text-slate-600">{t("dossiers.documents.noneAvailable")}</p> : (
                <div className="flex flex-col gap-2 sm:flex-row">
                  <select id="attach-existing" className="input" value={selected} onChange={(e) => setSelected(e.target.value)}>
                    <option value="">{t("dossiers.documents.select")}</option>
                    {available.map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
                  </select>
                  <button type="button" className="btn-secondary" disabled={!selected || busy} onClick={() => attach(selected)}>{t("dossiers.documents.attach")}</button>
                </div>
              )}
            </div>
          )}
          <FileUpload onUploaded={(id) => { void attach(id); }} onAnalyzed={() => { void refreshStatuses(); }} />
        </div>
      )}
    </Section>
  );
}

/* ------------------------------------------------------------------ Drafts */
function DraftsSection({ dossier, onQueued, t }: { dossier: Dossier; onQueued: () => void; t: Translate }) {
  const { locale } = useLocale();
  const { showToast } = useToast();
  const [kind, setKind] = useState<Draft["kind"]>("missing_documents");
  const [language, setLanguage] = useState<Locale>(locale);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function prepare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setDraft(null);
    const result = await api<Draft>(`/api/dossiers/${dossier.id}/drafts/${kind}?language=${language}`, {}, locale);
    setBusy(false);
    if (!result.ok) { setMessage(result.code === "nothing_to_draft" ? t("dossiers.drafts.nothing") : t(errorKeyForResult(result))); return; }
    setDraft(result.data);
  }

  async function queue() {
    if (!draft) return;
    setBusy(true);
    const result = await api<PendingAction & { duplicate: boolean }>(`/api/dossiers/${dossier.id}/actions`, post({ kind: draft.kind, language: draft.language }), locale);
    setBusy(false);
    if (!result.ok) { showToast(t(errorKeyForResult(result)), "error"); return; }
    showToast(t(result.data.duplicate ? "dossiers.drafts.duplicate" : "dossiers.drafts.queued"), "success");
    onQueued();
  }

  // A draft prepared before an edit no longer matches the file: hide it.
  useEffect(() => { setDraft(null); }, [dossier.version]);

  return (
    <Section id="drafts" title={t("dossiers.drafts.title")} intro={t("dossiers.drafts.intro")}>
      <form onSubmit={prepare} className="grid gap-3 sm:grid-cols-[1fr_auto_auto] sm:items-end">
        <div>
          <label htmlFor="draft-kind" className="field-label">{t("dossiers.drafts.title")}</label>
          <select id="draft-kind" className="input" value={kind} onChange={(e) => setKind(e.target.value as Draft["kind"])}>
            {(["missing_documents", "clarification"] as const).map((k) => <option key={k} value={k}>{t(`dossiers.drafts.kind.${k}`)}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="draft-lang" className="field-label">{t("dossiers.drafts.language")}</label>
          <select id="draft-lang" className="input" value={language} onChange={(e) => setLanguage(e.target.value as Locale)}>
            <option value="fr" lang="fr">Français</option>
            <option value="en" lang="en">English</option>
            <option value="ar" lang="ar">العربية</option>
          </select>
        </div>
        <button type="submit" className="btn-secondary" disabled={busy} aria-busy={busy}>{busy ? t("dossiers.drafts.preparing") : t("dossiers.drafts.prepare")}</button>
      </form>
      {message && <p role="status" className="rounded-xl bg-slate-50 p-3 text-sm text-slate-700">{message}</p>}
      {draft && (
        <div className="space-y-3" aria-live="polite">
          <DraftView draft={draft} to={draft.to} />
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-secondary" onClick={() => downloadDraft(draft, `brouillon-${dossier.fields.reference ?? dossier.id}.txt`)}>{t("dossiers.drafts.download")}</button>
            {!dossier.archived_at && <button type="button" className="btn-primary" disabled={busy} onClick={queue}>{t("dossiers.drafts.queue")}</button>}
          </div>
        </div>
      )}
    </Section>
  );
}

/* ------------------------------------------------------------------ Actions & management */
function ActionsSection({ dossier, t }: { dossier: Dossier; t: Translate }) {
  const { formatDateTime } = useLocale();
  const actions = dossier.actions ?? [];
  return (
    <Section id="actions" title={t("dossiers.actions.title")} actions={actions.length > 0 && <Link href="/approvals" className="link inline-flex min-h-11 items-center text-sm">{t("dossiers.actions.link")}</Link>}>
      {actions.length === 0 ? <p className="text-sm text-slate-600">{t("dossiers.actions.empty")}</p> : (
        <ul className="divide-y divide-slate-200 rounded-xl border border-slate-200">
          {actions.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
              <div>
                <p className="font-medium text-slate-900">{a.payload.kind ? t(`dossiers.drafts.kind.${a.payload.kind}`) : a.payload.label}</p>
                <p className="text-slate-600">
                  {a.created_at && formatDateTime(a.created_at)}
                  {a.done_at && <> · {t("approvals.doneAt", { date: formatDateTime(a.done_at) })}</>}
                </p>
              </div>
              <ActionStateBadge state={actionState(a)} />
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function ManageSection({ dossier, onChange, t }: { dossier: Dossier; onChange: Update; t: Translate }) {
  const { locale } = useLocale();
  const { showToast } = useToast();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const confirmRef = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (confirmDelete) confirmRef.current?.focus(); }, [confirmDelete]);

  async function toggleArchive() {
    setBusy(true);
    const result = await api<Dossier>(`/api/dossiers/${dossier.id}/${dossier.archived_at ? "unarchive" : "archive"}`, post(), locale);
    setBusy(false);
    if (!result.ok) { showToast(t(errorKeyForResult(result)), "error"); return; }
    onChange(result.data);
    showToast(t(result.data.archived_at ? "dossiers.manage.archived" : "dossiers.manage.unarchived"), "success");
  }

  async function remove() {
    setBusy(true);
    const result = await api<unknown>(`/api/dossiers/${dossier.id}`, del(), locale);
    setBusy(false);
    if (!result.ok) { showToast(t(errorKeyForResult(result)), "error"); return; }
    showToast(t("dossiers.manage.deleted"), "success");
    router.push("/dossiers");
  }

  return (
    <Section id="manage" title={t("dossiers.manage.title")}>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn-secondary" disabled={busy} onClick={toggleArchive}>{t(dossier.archived_at ? "dossiers.manage.unarchive" : "dossiers.manage.archive")}</button>
        {dossier.archived_at && !confirmDelete && <button type="button" className="btn-ghost-danger" onClick={() => setConfirmDelete(true)}><Icon name="trash" />{t("dossiers.manage.delete")}</button>}
      </div>
      {!dossier.archived_at && <p className="text-sm text-slate-600">{t("dossiers.manage.deleteHint")}</p>}
      {confirmDelete && (
        <div role="group" aria-labelledby="delete-question" className="space-y-3 rounded-xl border border-red-200 bg-red-50 p-4">
          <p id="delete-question" className="text-sm font-medium text-red-950">{t("dossiers.manage.delete.confirm")}</p>
          <div className="flex flex-wrap gap-2">
            <button ref={confirmRef} type="button" className="btn-danger" disabled={busy} onClick={remove}>{t("dossiers.manage.delete.yes")}</button>
            <button type="button" className="btn-secondary" disabled={busy} onClick={() => setConfirmDelete(false)}>{t("common.cancel")}</button>
          </div>
        </div>
      )}
    </Section>
  );
}

/* ------------------------------------------------------------------ Page */
export default function DossierPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params?.id);
  const { t, locale, formatDateTime } = useLocale();
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [error, setError] = useState<Fail | null>(null);

  const load = useCallback(async () => {
    setError(null);
    if (!Number.isInteger(id) || id <= 0) { setError({ status: 404 }); return; }
    const result = await api<Dossier>(`/api/dossiers/${id}`, {}, locale);
    if (!result.ok) { setError(result); return; }
    setDossier(result.data);
  }, [id, locale]);

  useEffect(() => { void load(); }, [load]);

  if (error) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <Link href="/dossiers" className="link inline-flex min-h-11 items-center text-sm">{t("dossiers.detail.back")}</Link>
        <ErrorState message={error.status === 0 || error.status >= 500 ? t("dossiers.detail.error") : t(errorKeyForResult(error))} onRetry={error.status === 404 ? undefined : load} />
      </div>
    );
  }
  if (!dossier) return <Loader label={t("dossiers.detail.loading")} />;

  const reviewLabels = dossier.fields_to_review.map((key) => t(`dossiers.field.${key}`)).join(", ");
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <Link href="/dossiers" className="link inline-flex min-h-11 items-center text-sm">{t("dossiers.detail.back")}</Link>
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="break-words text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl" dir="auto">
            {dossier.fields.reference || `${t("dossiers.noReference")} (#${dossier.id})`}
          </h1>
          <DossierStatusBadge status={dossier.status} />
          {dossier.archived_at && <span className="badge bg-slate-200 text-slate-800">{t("dossiers.archived")}</span>}
        </div>
        <p className="text-sm text-slate-600" dir="auto">
          {t(`dossiers.kind.${dossier.kind}`)}
          {dossier.fields.client_name && <> · {dossier.fields.client_name}</>}
          {dossier.created_at && <> · {t("dossiers.detail.created", { date: formatDateTime(dossier.created_at) })}</>}
          {dossier.updated_at && <> · {t("dossiers.detail.updated", { date: formatDateTime(dossier.updated_at) })}</>}
        </p>
        {dossier.source_run_id && <p className="text-sm text-slate-600">{t("dossiers.detail.fromRun", { id: dossier.source_run_id })}</p>}
      </div>
      {dossier.archived_at && <p className="alert-warning text-sm">{t("dossiers.detail.archivedNotice")}</p>}
      {dossier.fields_to_review.length > 0 && <p className="alert-warning flex items-start gap-2 text-sm"><Icon name="alert" className="mt-0.5 h-4 w-4" />{t("dossiers.detail.reviewNotice", { fields: reviewLabels })}</p>}

      <OrderProgress dossier={dossier} onChange={setDossier} reload={load} />
      <InfoSection dossier={dossier} onChange={setDossier} reload={load} t={t} />
      <ChecklistSection dossier={dossier} onChange={setDossier} t={t} />
      <DocumentsSection dossier={dossier} onChange={setDossier} t={t} />
      <DraftsSection dossier={dossier} onQueued={load} t={t} />
      <ActionsSection dossier={dossier} t={t} />
      <ManageSection dossier={dossier} onChange={setDossier} t={t} />
    </div>
  );
}
