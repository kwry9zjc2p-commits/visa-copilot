"use client";
import { useCallback, useEffect, useState } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { Loader } from "./Loader";
import { useLocale } from "../context/LocaleContext";

type Requirement = {
  id: number;
  label: string;
  status: "ok" | "a_confirmer";
  source_id?: number;
  source?: { title: string; url: string; consulted_at: string; verification_status: string } | null;
};
type ChecklistResponse = { status?: string; requirements?: Requirement[]; disclaimer?: string };

/** Only http(s) links from the registry are rendered as clickable sources. */
function safeUrl(url: string): string | null {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : null;
  } catch {
    return null;
  }
}

export function Checklist({ applicationId, destination, visaType }: { applicationId: number; destination: string; visaType: string }) {
  const [data, setData] = useState<ChecklistResponse | null>(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const { t, formatDate } = useLocale();

  const load = useCallback(() => {
    setLoading(true);
    setError(false);
    authedFetch(`${API_URL}/api/visas/checklist?application_id=${applicationId}`)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setData)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, [applicationId]);

  useEffect(() => { load(); }, [load, destination, visaType]);

  const heading = <h2 id="checklist-title" className="text-xl font-bold tracking-tight text-slate-900">{t("checklist.title")}</h2>;

  let body: React.ReactNode;
  if (loading) {
    body = <Loader />;
  } else if (error) {
    body = (
      <div className="alert-error flex flex-col gap-3 text-sm sm:flex-row sm:items-center sm:justify-between" role="alert">
        <span>{t("checklist.error")}</span>
        <button type="button" onClick={load} className="btn-secondary min-h-10 py-2 text-sm">{t("common.retry")}</button>
      </div>
    );
  } else if (!data) {
    body = null;
  } else if (data.status === "unsupported_combination") {
    body = <p className="alert-warning text-sm leading-relaxed">{t("checklist.unsupported")}</p>;
  } else if (!data.requirements || data.requirements.length === 0) {
    body = <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700">{t("checklist.empty")}</p>;
  } else {
    body = (
      <ul className="divide-y divide-slate-200 rounded-xl border border-slate-200">
        {data.requirements.map((r) => {
          const href = r.source ? safeUrl(r.source.url) : null;
          return (
            <li key={r.id} className="space-y-2 p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <span className="font-semibold text-slate-900">{r.label}</span>
                <span className={`badge ${r.status === "ok" ? "badge-ok" : "badge-review"}`}>
                  {r.status === "ok" ? t("checklist.ok") : t("checklist.review")}
                </span>
              </div>
              <p className="text-sm text-slate-700">{t("checklist.documentGuidance")}</p>
              {r.source ? (
                <p className="text-sm text-slate-600">
                  {t("checklist.source.label")}{" "}
                  {href ? (
                    <a href={href} target="_blank" rel="noopener noreferrer" className="link">
                      {r.source.title}
                      <span className="sr-only"> {t("common.opensNewTab")}</span>
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="ms-1 inline h-3.5 w-3.5 align-[-2px] rtl:-scale-x-100" aria-hidden="true">
                        <path d="M14 5h5v5M19 5l-8 8M18 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h4" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    </a>
                  ) : (
                    <span className="font-medium text-slate-800">{r.source.title}</span>
                  )}
                  <span className="mx-1.5 text-slate-400" aria-hidden="true">·</span>
                  {t("checklist.checked")} <time dateTime={r.source.consulted_at}>{formatDate(r.source.consulted_at)}</time>
                </p>
              ) : (
                <p className="text-sm font-medium text-amber-900">{t("checklist.source.unavailable")}</p>
              )}
            </li>
          );
        })}
      </ul>
    );
  }

  return (
    <section className="card space-y-4" aria-labelledby="checklist-title" aria-busy={loading}>
      <div className="space-y-1">
        {heading}
        <p className="text-sm text-slate-600">{t("checklist.intro")}</p>
      </div>
      {body}
      <div className="space-y-1 rounded-xl bg-slate-100 p-4 text-sm leading-relaxed text-slate-700">
        <p className="font-semibold text-slate-800">{t("checklist.official")}</p>
        <p>{t("checklist.disclaimer")}</p>
      </div>
    </section>
  );
}
