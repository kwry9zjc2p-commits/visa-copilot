"use client";

import { FormEvent, useId, useState } from "react";
import { useLocale } from "../context/LocaleContext";
import { api, post } from "../lib/automations";
import { MAX_PASTED_CHARS, type ImportResult } from "../lib/dossiers";
import { errorKeyForResult } from "../lib/errors";

type Props = {
  /** Without a dossier id a new file is created; otherwise only its empty fields are completed. */
  dossierId?: number;
  onDone: (result: ImportResult) => void;
};

/**
 * Paste an order e-mail or purchase order. The server applies the same deterministic extraction as
 * the order automation; every value taken is marked "to check" and the pasted text is not stored.
 */
export function PasteOrderText({ dossierId, onDone }: Props) {
  const { t, locale } = useLocale();
  const id = useId();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [report, setReport] = useState<ImportResult | null>(null);
  const tooLong = text.length > MAX_PASTED_CHARS;
  const max = MAX_PASTED_CHARS.toLocaleString(locale === "ar" ? "ar" : locale);

  function fieldLabel(key: string): string {
    return key.startsWith("checklist:") ? t("orders.paste.checklistItem") : t(`dossiers.field.${key}`);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setReport(null);
    if (!text.trim()) { setError(t("orders.paste.empty")); return; }
    if (tooLong) { setError(t("orders.paste.tooLong", { max })); return; }
    setBusy(true);
    const path = dossierId ? `/api/dossiers/${dossierId}/import-text` : "/api/dossiers/from-text";
    const result = await api<ImportResult>(path, post({ text }), locale);
    setBusy(false);
    if (!result.ok) {
      if (result.code === "nothing_to_import") setError(t("orders.paste.nothing"));
      else setError(result.status === 0 || result.status >= 500 ? t("orders.paste.error") : t(errorKeyForResult(result)));
      return;
    }
    if (dossierId) { setReport(result.data); setText(""); }
    onDone(result.data);
  }

  return (
    <form onSubmit={submit} className="space-y-3" noValidate>
      <p className="text-sm text-slate-700">{t("orders.paste.intro")}</p>
      <div>
        <label htmlFor={`${id}-text`} className="field-label">{t("orders.paste.label")}</label>
        <textarea
          id={`${id}-text`}
          className="input min-h-40 font-normal"
          dir="auto"
          value={text}
          onChange={(e) => setText(e.target.value)}
          aria-describedby={`${id}-hint ${id}-count${error ? ` ${id}-error` : ""}`}
          aria-invalid={Boolean(error) || tooLong}
        />
        <p id={`${id}-hint`} className="field-hint">{t("orders.paste.hint", { max })}</p>
        <p id={`${id}-count`} className={`text-xs ${tooLong ? "font-semibold text-red-700" : "text-slate-500"}`} aria-live="polite">
          {t("orders.paste.count", { count: text.length.toLocaleString(locale === "ar" ? "ar" : locale), max })}
        </p>
        {error && <p id={`${id}-error`} role="alert" className="field-error">{error}</p>}
      </div>
      <button type="submit" className="btn-primary" disabled={busy} aria-busy={busy}>
        {busy ? t("orders.paste.busy") : t(dossierId ? "orders.paste.submitImport" : "orders.paste.submitCreate")}
      </button>
      {report && (
        <div role="status" className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm text-slate-800">
          <p>{report.filled.length > 0 ? t("orders.paste.filled", { fields: [...new Set(report.filled.map(fieldLabel))].join(", ") }) : t("orders.paste.noneFilled")}</p>
          {report.conflicts.length > 0 && (
            <>
              <p className="font-medium">{t("orders.paste.conflicts")}</p>
              <ul className="list-disc space-y-1 ps-5" dir="auto">
                {report.conflicts.map((c) => (
                  <li key={c.field}>{t("orders.paste.conflict", { field: fieldLabel(c.field), current: c.current ?? "—", found: c.found ?? "—" })}</li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </form>
  );
}
