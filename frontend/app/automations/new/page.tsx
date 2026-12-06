"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useRef, useState } from "react";
import { Loader } from "../../../components/Loader";
import { ErrorState, Icon, PageHeader } from "../../../components/ui";
import { useLocale } from "../../../context/LocaleContext";
import { api, post, type AutomationDetail, type Catalog, type MatchResult, type Profile, type TemplateSummary } from "../../../lib/automations";
import { errorKeyForResult } from "../../../lib/errors";

type Setup = { templates: TemplateSummary[]; limit: number; sectorSet: boolean };

function BuilderContent() {
  const { t, locale } = useLocale();
  const router = useRouter();
  const params = useSearchParams();
  const preselected = params.get("template");
  const [setup, setSetup] = useState<Setup | null>(null);
  const [loadError, setLoadError] = useState("");
  const [description, setDescription] = useState("");
  const [fieldError, setFieldError] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [match, setMatch] = useState<MatchResult | null>(null);
  const [chosen, setChosen] = useState<TemplateSummary | null>(null);
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  async function loadSetup() {
    setLoadError("");
    const [profile, catalog] = await Promise.all([api<Profile>("/api/profile"), api<Catalog>("/api/catalog", {}, locale)]);
    if (!profile.ok || !catalog.ok) {
      const failed = !profile.ok ? profile : catalog;
      setLoadError(t(failed.ok ? "errors.generic" : errorKeyForResult(failed)));
      return;
    }
    const sector = catalog.data.sectors.find((s) => s.id === profile.data.business_sector);
    const templates = sector?.templates ?? [];
    setSetup({ templates, limit: catalog.data.limits.description, sectorSet: Boolean(profile.data.business_sector) });
    const pre = templates.find((tpl) => tpl.id === preselected);
    if (pre) {
      setDescription((current) => current || pre.example);
      setChosen(pre);
      setName((current) => current || pre.title);
    }
  }

  useEffect(() => {
    loadSetup();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [locale]);

  useEffect(() => {
    if (match || chosen) resultRef.current?.focus();
  }, [match, chosen]);

  function validate(): boolean {
    const value = description.trim();
    if (!value) setFieldError(t("builder.describe.error.required"));
    else if (value.length < 10) setFieldError(t("builder.describe.error.short"));
    else {
      setFieldError("");
      return true;
    }
    textareaRef.current?.focus();
    return false;
  }

  async function analyze(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitError("");
    if (!validate()) return;
    setAnalyzing(true);
    setChosen(null);
    const result = await api<MatchResult>("/api/automations/match", post({ description: description.trim() }), locale);
    setAnalyzing(false);
    if (!result.ok) {
      setSubmitError(t(errorKeyForResult(result)));
      return;
    }
    setMatch(result.data);
    if (result.data.status === "matched") {
      setChosen(result.data.template);
      setName(result.data.template.title);
    } else if (result.data.status === "too_short") {
      setFieldError(t("builder.describe.error.short"));
      textareaRef.current?.focus();
    }
  }

  function choose(template: TemplateSummary) {
    setChosen(template);
    setName(template.title);
    if (!description.trim()) setDescription(template.example);
  }

  async function create() {
    if (!chosen) return;
    if (!validate()) return;
    setCreating(true);
    setSubmitError("");
    const result = await api<AutomationDetail>(
      "/api/automations",
      post({ template_id: chosen.id, description: description.trim(), name: name.trim() || undefined }),
      locale,
    );
    if (!result.ok) {
      setCreating(false);
      setSubmitError(t(errorKeyForResult(result)));
      return;
    }
    router.push(`/automations/${result.data.id}`);
  }

  if (loadError) return <ErrorState message={loadError} onRetry={loadSetup} />;
  if (!setup) return <Loader />;

  const back = (
    <Link href="/" className="link inline-flex min-h-11 items-center gap-1 text-sm">
      <Icon name="arrow" className="h-4 w-4 rotate-180 rtl:rotate-0" />{t("builder.back")}
    </Link>
  );

  if (!setup.sectorSet || setup.templates.length === 0) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        {back}
        <PageHeader title={t("builder.title")} />
        <p className="alert-warning">{setup.sectorSet ? t("builder.out.sector_unavailable") : t("builder.sectorFirst")}</p>
      </div>
    );
  }

  const outOfScope = match && match.status !== "matched" && match.status !== "too_short" && !chosen;
  const outReason = match?.status === "out_of_scope" ? match.reason : match?.status === "sector_unavailable" ? "sector_unavailable" : null;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {back}
      <PageHeader title={t("builder.title")} intro={t("builder.intro")} />

      <form onSubmit={analyze} noValidate className="card space-y-5">
        <div className="space-y-1.5">
          <label htmlFor="description" className="field-label">{t("builder.describe.label")}</label>
          <p id="description-hint" className="field-hint">{t("builder.describe.hint")}</p>
          <textarea
            id="description"
            ref={textareaRef}
            rows={4}
            maxLength={setup.limit}
            value={description}
            onChange={(e) => { setDescription(e.target.value); setMatch(null); if (fieldError) setFieldError(""); }}
            aria-invalid={Boolean(fieldError)}
            aria-describedby={`description-hint${fieldError ? " description-error" : ""}`}
            className="input min-h-28"
            dir="auto"
          />
          {fieldError && <p id="description-error" className="field-error">{fieldError}</p>}
        </div>

        <div className="space-y-2">
          <p className="text-sm font-semibold text-slate-800">{t("builder.examples")}</p>
          <div className="flex flex-wrap gap-2">
            {setup.templates.map((template) => (
              <button
                key={template.id}
                type="button"
                onClick={() => { setDescription(template.example); setFieldError(""); setMatch(null); setChosen(null); }}
                aria-label={t("builder.examples.use", { title: template.title })}
                className="min-h-11 rounded-full border border-slate-300 bg-white px-4 text-sm text-slate-800 hover:border-blue-400 hover:bg-blue-50"
              >
                {template.title}
              </button>
            ))}
          </div>
        </div>

        <button type="submit" disabled={analyzing} aria-busy={analyzing} className="btn-primary">
          {analyzing ? t("builder.analyzing") : t("builder.analyze")}
        </button>
      </form>

      {submitError && <p role="alert" className="alert-error text-sm">{submitError}</p>}

      <div ref={resultRef} tabIndex={-1} aria-live="polite" className="outline-none">
        {outOfScope && outReason && (
          <section className="card space-y-4 border-amber-300" aria-labelledby="out-title">
            <h2 id="out-title" className="flex items-center gap-2 text-lg font-semibold text-amber-950"><Icon name="alert" />{t("builder.out.title")}</h2>
            <p className="leading-relaxed text-slate-800">{t(`builder.out.${outReason}`)}</p>
            {outReason !== "sector_unavailable" && (
              <div className="space-y-2">
                <p className="text-sm font-semibold text-slate-800">{t("builder.out.supported")}</p>
                <ul className="space-y-2">
                  {setup.templates.map((template) => (
                    <li key={template.id} className="flex flex-col gap-2 rounded-xl border border-slate-200 p-3 sm:flex-row sm:items-center sm:justify-between">
                      <span className="text-sm"><span className="font-semibold text-slate-900">{template.title}</span><span className="block text-slate-600">{template.description}</span></span>
                      <button type="button" onClick={() => choose(template)} className="btn-secondary shrink-0 py-2 text-sm" aria-label={t("builder.choose", { title: template.title })}>
                        {t("common.choose")}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}

        {chosen && (
          <section className="card space-y-4 border-emerald-300" aria-labelledby="matched-title">
            <div className="space-y-1">
              <h2 id="matched-title" className="flex items-center gap-2 text-lg font-semibold text-emerald-950"><Icon name="check" />{t("builder.matched.title")}</h2>
              <p className="text-slate-800">{t("builder.matched.text", { title: chosen.title })}</p>
              <p className="text-sm text-slate-600">{chosen.description}</p>
            </div>
            {match?.status === "matched" && match.alternatives.length > 0 && (
              <div className="text-sm">
                <p className="text-slate-700">{t("builder.matched.alternatives")}</p>
                <div className="mt-1 flex flex-wrap gap-2">
                  {match.alternatives.map((alt) => (
                    <button key={alt.id} type="button" onClick={() => choose(alt)} className="link min-h-11">{alt.title}</button>
                  ))}
                </div>
              </div>
            )}
            <div className="space-y-1.5">
              <label htmlFor="automation-name" className="field-label">{t("builder.name.label")} <span className="font-normal text-slate-500">({t("common.optional")})</span></label>
              <input id="automation-name" className="input" maxLength={120} value={name} onChange={(e) => setName(e.target.value)} dir="auto" />
            </div>
            <button type="button" onClick={create} disabled={creating} aria-busy={creating} className="btn-primary inline-flex items-center gap-2">
              {creating ? t("builder.creating") : t("builder.create")}{!creating && <Icon name="arrow" />}
            </button>
          </section>
        )}
      </div>
    </div>
  );
}

export default function NewAutomationPage() {
  return (
    <Suspense fallback={<Loader />}>
      <BuilderContent />
    </Suspense>
  );
}
