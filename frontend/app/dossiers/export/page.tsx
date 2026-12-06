"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Loader } from "../../../components/Loader";
import { ErrorState, PageHeader } from "../../../components/ui";
import { useLocale } from "../../../context/LocaleContext";
import { useToast } from "../../../context/ToastContext";
import { api } from "../../../lib/automations";
import { DOSSIER_STATUSES, downloadCsv, type ExportPreview } from "../../../lib/dossiers";
import { errorKeyForResult } from "../../../lib/errors";

const DEFAULT_COLUMNS = ["reference", "client_name", "status", "requested_date", "destination", "incoterm", "currency", "total_amount", "items", "checklist_missing"];

export default function ExportPage() {
  const { t, locale } = useLocale();
  const { showToast } = useToast();
  const [columns, setColumns] = useState<string[]>(DEFAULT_COLUMNS);
  const [separator, setSeparator] = useState<";" | ",">(";");
  const [status, setStatus] = useState("");
  const [archived, setArchived] = useState<"false" | "all">("false");
  const [preview, setPreview] = useState<ExportPreview | null>(null);
  const [available, setAvailable] = useState<ExportPreview["available"]>([]);
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState(false);

  const query = useCallback((extra: Record<string, string> = {}) => {
    const params = new URLSearchParams({ columns: columns.join(","), lang: locale, ...extra });
    if (status) params.set("status", status);
    if (archived !== "false") params.set("archived", archived);
    return `?${params.toString()}`;
  }, [archived, columns, locale, status]);

  const load = useCallback(async () => {
    setError("");
    if (columns.length === 0) { setPreview(null); return; }
    setPreview(null);
    const result = await api<ExportPreview>(`/api/dossiers/export/preview${query()}`);
    if (!result.ok) { setError(result.status === 0 || result.status >= 500 ? t("dossiers.export.error") : t(errorKeyForResult(result))); return; }
    setPreview(result.data);
    setAvailable(result.data.available);
  }, [columns.length, query, t]);

  useEffect(() => { void load(); }, [load]);

  function toggle(key: string) {
    // Keep the order of the available columns, whatever the click order.
    setColumns((current) => {
      const next = current.includes(key) ? current.filter((c) => c !== key) : [...current, key];
      const order = available.map((c) => c.key);
      return next.sort((a, b) => order.indexOf(a) - order.indexOf(b));
    });
  }

  async function download() {
    setDownloading(true);
    const result = await downloadCsv(query({ separator }));
    setDownloading(false);
    if (!result.ok) { showToast(t(errorKeyForResult(result)), "error"); return; }
    showToast(t("dossiers.export.done"), "success");
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <Link href="/dossiers" className="link inline-flex min-h-11 items-center text-sm">{t("dossiers.detail.back")}</Link>
      <PageHeader title={t("dossiers.export.title")} intro={t("dossiers.export.intro")} />

      <section className="card space-y-5">
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label htmlFor="export-status" className="field-label">{t("dossiers.filter.status")}</label>
            <select id="export-status" className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">{t("dossiers.filter.any")}</option>
              {DOSSIER_STATUSES.map((s) => <option key={s} value={s}>{t(`dossiers.status.${s}`)}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="export-archived" className="field-label">{t("dossiers.filter.archived")}</label>
            <select id="export-archived" className="input" value={archived} onChange={(e) => setArchived(e.target.value as "false" | "all")}>
              <option value="false">{t("dossiers.filter.archived.false")}</option>
              <option value="all">{t("dossiers.filter.archived.all")}</option>
            </select>
          </div>
          <div>
            <label htmlFor="export-separator" className="field-label">{t("dossiers.export.separator")}</label>
            <select id="export-separator" className="input" value={separator} onChange={(e) => setSeparator(e.target.value as ";" | ",")}>
              <option value=";">{t("dossiers.export.separator.semicolon")}</option>
              <option value=",">{t("dossiers.export.separator.comma")}</option>
            </select>
          </div>
        </div>

        <fieldset>
          <legend className="field-label">{t("dossiers.export.columns")}</legend>
          <div className="grid gap-1 sm:grid-cols-3">
            {available.map((column) => (
              <label key={column.key} className="inline-flex min-h-10 items-center gap-2 text-sm text-slate-800">
                <input type="checkbox" className="h-4 w-4" checked={columns.includes(column.key)} onChange={() => toggle(column.key)} />
                {column.label}
              </label>
            ))}
          </div>
          {columns.length === 0 && <p role="alert" className="field-error">{t("dossiers.export.noColumns")}</p>}
        </fieldset>
      </section>

      <section className="card space-y-4" aria-labelledby="preview-title" aria-live="polite">
        <h2 id="preview-title" className="text-lg font-semibold text-slate-950">{t("dossiers.export.preview")}</h2>
        {error ? <ErrorState message={error} onRetry={load} /> : columns.length === 0 ? null : preview === null ? <Loader /> : (
          <>
            <p className="text-sm text-slate-700">{preview.total === 0 ? t("dossiers.export.previewEmpty") : t("dossiers.export.previewTotal", { total: preview.total })}</p>
            {preview.rows.length > 0 && (
              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-slate-700">
                    <tr>{preview.columns.map((c) => <th key={c.key} scope="col" className="whitespace-nowrap px-3 py-2 text-start">{c.label}</th>)}</tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {preview.rows.map((row, i) => (
                      <tr key={i}>{row.map((cell, j) => <td key={j} className="max-w-xs truncate px-3 py-2" dir="auto" title={cell}>{cell}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <button type="button" className="btn-primary" disabled={downloading || preview.total === 0} aria-busy={downloading} onClick={download}>
              {downloading ? t("dossiers.export.downloading") : t("dossiers.export.download")}
            </button>
          </>
        )}
      </section>
    </div>
  );
}
