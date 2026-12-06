"use client";

import { useLocale } from "../context/LocaleContext";
import { useToast } from "../context/ToastContext";
import type { EmailDraft, RunOutput } from "../lib/automations";
import { Icon } from "./ui";

function formatValue(value: unknown): string {
  if (Array.isArray(value)) return value.join(" · ");
  if (value === null || value === undefined) return "";
  return String(value);
}

export function DraftView({ draft, to }: { draft: EmailDraft; to?: string | null }) {
  const { t } = useLocale();
  const { showToast } = useToast();
  async function copy() {
    try {
      await navigator.clipboard.writeText(`${draft.subject}\n\n${draft.body}`);
      showToast(t("common.copied"), "success");
    } catch {
      showToast(t("common.copyError"), "error");
    }
  }
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50">
      <dl className="grid gap-1 border-b border-slate-200 px-4 py-3 text-sm sm:grid-cols-[auto_1fr] sm:gap-x-4">
        {to !== undefined && (
          <>
            <dt className="font-semibold text-slate-700">{t("result.to")}</dt>
            <dd className="break-all text-slate-900" dir="ltr">{to || <span className="text-amber-900" dir="auto">{t("result.toUnknown")}</span>}</dd>
          </>
        )}
        <dt className="font-semibold text-slate-700">{t("result.subject")}</dt>
        <dd className="text-slate-900" dir="auto">{draft.subject}</dd>
      </dl>
      <pre dir={draft.language === "ar" ? "rtl" : "ltr"} lang={draft.language} className="max-h-80 overflow-auto whitespace-pre-wrap break-words px-4 py-3 font-sans text-sm leading-relaxed text-slate-900">{draft.body}</pre>
      <div className="border-t border-slate-200 px-4 py-2">
        <button type="button" onClick={copy} className="inline-flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm font-semibold text-blue-800 hover:bg-blue-50">
          <Icon name="copy" />{t("common.copy")}
        </button>
      </div>
    </div>
  );
}

export function RunResult({ output, headingLevel = 3, correctionHint = false }: { output: RunOutput; headingLevel?: 3 | 4; correctionHint?: boolean }) {
  const { t } = useLocale();
  const H = headingLevel === 3 ? "h3" : "h4";
  const email = output.proposed_actions.find((action) => action.type === "send_email");
  const toReview = output.fields.filter((f) => f.value && f.needs_review).length;
  const notFound = output.fields.filter((f) => !f.value).length;
  const recipient = email ? ((email.payload.to as string | null | undefined) ?? null) : undefined;

  return (
    <div className="space-y-5">
      {output.warnings.length > 0 && (
        <ul className="alert-warning space-y-1.5 text-sm">
          {output.warnings.map((code) => (
            <li key={code} className="flex items-start gap-2"><Icon name="alert" className="mt-0.5 h-4 w-4" />{t(`result.warning.${code}`)}</li>
          ))}
        </ul>
      )}

      {output.fields.length > 0 && (
        <section className="space-y-2">
          <H className="font-semibold text-slate-900">{t("result.fields")}</H>
          {(toReview > 0 || notFound > 0) && (
            <p className="text-sm text-slate-700">{t("result.fields.summary", { review: toReview, missing: notFound })}</p>
          )}
          <dl className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white">
            {output.fields.map((field) => (
              <div key={field.key} className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-start sm:gap-4">
                <dt className="text-sm font-semibold text-slate-700 sm:w-48 sm:shrink-0">{field.label}</dt>
                <dd className="flex min-w-0 flex-1 flex-wrap items-start justify-between gap-2">
                  <span className={`min-w-0 break-words ${field.value ? "text-slate-900" : "italic text-slate-500"}`} dir="auto">
                    {field.value ? formatValue(field.value) : t("result.notFound")}
                  </span>
                  {field.value && (
                    <span className={`badge ${field.needs_review ? "badge-review" : "badge-ok"}`}>
                      {field.needs_review ? t("result.review") : t("result.ok")}
                    </span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
          {correctionHint && (toReview > 0 || notFound > 0) && (
            <p className="flex items-start gap-2 text-sm text-slate-700"><Icon name="info" className="mt-0.5 h-4 w-4" />{t("result.fields.correct")}</p>
          )}
        </section>
      )}

      {output.documents && (
        <section className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <H className="mb-2 text-sm font-semibold text-slate-900">{t("result.present")}</H>
            <ul className="space-y-1 text-sm text-slate-800">
              {output.documents.present.length ? output.documents.present.map((doc) => (
                <li key={doc} className="flex items-center gap-2"><Icon name="check" className="h-4 w-4 text-emerald-700" />{doc}</li>
              )) : <li className="text-slate-500">{t("result.none")}</li>}
            </ul>
          </div>
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-4">
            <H className="mb-2 text-sm font-semibold text-amber-950">{t("result.absent")}</H>
            <ul className="space-y-1 text-sm text-amber-950">
              {output.documents.missing.length ? output.documents.missing.map((doc) => (
                <li key={doc} className="flex items-center gap-2"><Icon name="alert" className="h-4 w-4" />{doc}</li>
              )) : <li>{t("result.none")}</li>}
            </ul>
          </div>
        </section>
      )}

      {!output.documents && output.missing.length > 0 && (
        <div className="text-sm text-slate-700"><p className="font-semibold text-slate-900">{t("result.missing")}</p><p dir="auto">{output.missing.join(" · ")}</p></div>
      )}

      {output.draft && (
        <section className="space-y-2">
          <H className="font-semibold text-slate-900">{t("result.draft")}</H>
          <DraftView draft={output.draft} to={recipient} />
        </section>
      )}

      {output.proposed_actions.length > 0 && (
        <section className="space-y-2">
          <H className="font-semibold text-slate-900">{t("result.actions")}</H>
          <ul className="space-y-2">
            {output.proposed_actions.map((action, index) => (
              <li key={`${action.type}-${index}`} className="flex items-start gap-3 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm text-indigo-950">
                <Icon name="lock" className="mt-0.5 h-4 w-4" />
                <span>
                  <span className="font-semibold">{action.label}</span>
                  {action.type === "update_record" && typeof action.payload.target === "string" && (
                    <span className="block text-indigo-900">{t("result.target")} — {t(`result.target.${action.payload.target}`)}</span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
