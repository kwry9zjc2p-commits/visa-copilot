"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { useToast } from "../context/ToastContext";
import { useLocale } from "../context/LocaleContext";
import { Checklist } from "../components/Checklist";
import { FileUpload } from "../components/FileUpload";
import { DocumentLibrary } from "../components/DocumentLibrary";

type FieldName = "destination" | "purpose" | "duration" | "nationality" | "residence";
type Values = Record<FieldName, string>;

const emptyValues: Values = { destination: "", purpose: "", duration: "", nationality: "", residence: "" };
const fieldsByStep: FieldName[][] = [["destination"], ["purpose", "duration"], ["nationality", "residence"], []];
const labelKey: Record<FieldName, string> = {
  destination: "wizard.destination",
  purpose: "wizard.purpose",
  duration: "wizard.duration",
  nationality: "wizard.nationality",
  residence: "wizard.residence",
};

function ArrowIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4 rtl:-scale-x-100" aria-hidden="true">
      <path d="M5 12h14M13 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function Home() {
  const [step, setStep] = useState(0);
  const [values, setValues] = useState<Values>(emptyValues);
  const [errors, setErrors] = useState<Partial<Record<FieldName, string>>>({});
  const [submitError, setSubmitError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [createdId, setCreatedId] = useState<number | null>(null);
  const [libraryKey, setLibraryKey] = useState(0);
  const { showToast } = useToast();
  const { t } = useLocale();
  const steps = [t("wizard.step1"), t("wizard.step2"), t("wizard.step3"), t("wizard.step4")];
  const wizardRef = useRef<HTMLElement>(null);
  const wizardTitleRef = useRef<HTMLHeadingElement>(null);
  const successRef = useRef<HTMLHeadingElement>(null);
  const inputRefs = useRef<Partial<Record<FieldName, HTMLInputElement | null>>>({});
  const stepChanged = useRef(false);

  useEffect(() => {
    if (stepChanged.current) wizardTitleRef.current?.focus();
  }, [step]);

  useEffect(() => {
    if (createdId !== null) successRef.current?.focus();
  }, [createdId]);

  function update(name: FieldName, value: string) {
    setValues((current) => ({ ...current, [name]: value }));
    if (errors[name]) setErrors((current) => ({ ...current, [name]: undefined }));
  }

  function goTo(target: number) {
    stepChanged.current = true;
    setErrors({});
    setSubmitError("");
    setStep(target);
  }

  function startNewApplication() {
    if (createdId !== null) {
      setCreatedId(null);
      setValues(emptyValues);
    }
    stepChanged.current = true;
    setErrors({});
    setSubmitError("");
    setStep(0);
    window.setTimeout(() => {
      wizardRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      wizardTitleRef.current?.focus();
    }, 50);
  }

  function validateStep(): boolean {
    const next: Partial<Record<FieldName, string>> = {};
    for (const name of fieldsByStep[step]) {
      if (!values[name].trim()) next[name] = t(`wizard.error.${name}`);
    }
    setErrors(next);
    const firstInvalid = fieldsByStep[step].find((name) => next[name]);
    if (firstInvalid) inputRefs.current[firstInvalid]?.focus();
    return !firstInvalid;
  }

  async function submit() {
    if (submitting) return;
    setSubmitting(true);
    setSubmitError("");
    try {
      const response = await authedFetch(`${API_URL}/api/visas/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          nationality: values.nationality.trim(),
          destination: values.destination.trim(),
          visa_type: "short_stay",
          purpose: values.purpose.trim(),
          duration: values.duration.trim(),
          residence_country: values.residence.trim(),
        }),
      });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data || typeof data.id !== "number") throw new Error("create_failed");
      setCreatedId(data.id);
      showToast(t("home.created"), "success");
    } catch {
      setSubmitError(t("wizard.error.submit"));
    } finally {
      setSubmitting(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (step < steps.length - 1) {
      if (validateStep()) goTo(step + 1);
      return;
    }
    void submit();
  }

  const stepLabel = t("wizard.stepOf", { current: step + 1, total: steps.length });

  return (
    <div className="space-y-6 sm:space-y-8">
      <section className="rounded-3xl bg-blue-950 px-6 py-8 text-white sm:px-10 sm:py-12" aria-labelledby="home-title">
        <div className="max-w-3xl">
          <h1 id="home-title" className="max-w-2xl text-balance text-3xl font-bold leading-tight tracking-tight sm:text-4xl lg:text-5xl">{t("home.title")}</h1>
          <p className="mt-4 max-w-2xl text-base leading-7 text-blue-100 sm:text-lg">{t("home.subtitle")}</p>
          <button type="button" onClick={startNewApplication} className="mt-7 inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 font-semibold text-blue-950 transition hover:bg-blue-50 focus-visible:ring-white focus-visible:ring-offset-blue-950">
            {createdId !== null ? t("home.cta.done") : t("home.cta")}
            <ArrowIcon />
          </button>
        </div>
        <ol className="mt-9 grid max-w-3xl gap-3 border-t border-white/15 pt-5 text-sm sm:grid-cols-3">
          {[t("wizard.step1"), t("wizard.step2"), t("wizard.step3")].map((label, index) => (
            <li key={label} className="flex items-center gap-2 text-blue-100">
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-white/15 text-xs font-bold text-white" aria-hidden="true">{index + 1}</span>{label}
            </li>
          ))}
        </ol>
      </section>

      <section className="alert-warning flex gap-3" aria-labelledby="disclaimer-title">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" aria-hidden="true">
          <circle cx="12" cy="12" r="9" />
          <path d="M12 8v5m0 3h.01" strokeLinecap="round" />
        </svg>
        <div>
          <h2 id="disclaimer-title" className="mb-2 font-semibold">{t("home.disclaimer.title")}</h2>
          <ul className="list-disc space-y-1 ps-5 text-sm leading-relaxed">
            <li>{t("home.disclaimer.1")}</li>
            <li>{t("home.disclaimer.2")}</li>
            <li>{t("home.disclaimer.3")}</li>
          </ul>
        </div>
      </section>

      {createdId !== null && (
        <>
          <div className="alert-success flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 ref={successRef} tabIndex={-1} className="font-semibold text-emerald-950 focus:outline-none">{t("home.created")}</h2>
              <p className="mt-1 text-sm text-emerald-900" dir="auto">{t("home.created.detail", { id: createdId, destination: values.destination.trim() })}</p>
            </div>
            <button type="button" onClick={startNewApplication} className="btn-secondary">{t("home.cta.done")}</button>
          </div>
          <Checklist applicationId={createdId} destination={values.destination} visaType="short_stay" />
        </>
      )}

      {createdId === null && (
        <section ref={wizardRef} id="wizard" className="card scroll-mt-24" aria-labelledby="wizard-title">
          <form noValidate onSubmit={handleSubmit} className="space-y-6">
            <div className="space-y-3">
              <p className="text-sm font-medium text-slate-600">{stepLabel}</p>
              <ol aria-label={t("wizard.aria")} className="grid grid-cols-4 gap-2">
                {steps.map((label, index) => (
                  <li key={label} aria-current={index === step ? "step" : undefined} className="space-y-1.5">
                    <span aria-hidden="true" className={`block h-1.5 rounded-full transition-colors ${index <= step ? "bg-blue-700" : "bg-slate-200"}`} />
                    <span className={`hidden text-xs sm:block ${index === step ? "font-semibold text-slate-900" : "text-slate-600"}`}>
                      {label}
                    </span>
                    <span className="sr-only sm:hidden">{label}</span>
                    {index < step && <span className="sr-only">({t("wizard.step.done")})</span>}
                    {index === step && <span className="sr-only">({t("wizard.step.current")})</span>}
                  </li>
                ))}
              </ol>
            </div>

            <div className="space-y-1">
              <h2 ref={wizardTitleRef} tabIndex={-1} id="wizard-title" className="text-xl font-bold tracking-tight text-slate-900 focus:outline-none sm:text-2xl">{steps[step]}</h2>
              {step < 3 && <p className="text-sm text-slate-600">{t("common.requiredHint")}</p>}
            </div>

            {step < 3 && (
              <div className="space-y-5">
                {fieldsByStep[step].map((name) => (
                  <div key={name}>
                    <label htmlFor={name} className="field-label">{t(labelKey[name])}</label>
                    <input
                      ref={(node) => { inputRefs.current[name] = node; }}
                      id={name}
                      name={name}
                      className="input"
                      value={values[name]}
                      required
                      autoComplete="off"
                      dir="auto"
                      onChange={(event) => update(name, event.target.value)}
                      placeholder={t(`wizard.example.${name}`)}
                      aria-invalid={Boolean(errors[name])}
                      aria-describedby={errors[name] ? `${name}-error` : undefined}
                    />
                    {errors[name] && <p id={`${name}-error`} className="field-error">{errors[name]}</p>}
                  </div>
                ))}
              </div>
            )}

            {step === 3 && (
              <div className="space-y-4">
                <dl className="divide-y divide-slate-200 rounded-xl border border-slate-200">
                  {(Object.keys(labelKey) as FieldName[]).map((name) => {
                    const targetStep = fieldsByStep.findIndex((group) => group.includes(name));
                    return (
                      <div key={name} className="flex flex-wrap items-center justify-between gap-2 p-4">
                        <div className="min-w-0">
                          <dt className="text-sm text-slate-600">{t(labelKey[name])}</dt>
                          <dd className="break-words font-semibold text-slate-900" dir="auto">{values[name]}</dd>
                        </div>
                        <button type="button" onClick={() => goTo(targetStep)} className="rounded-lg px-3 py-2 text-sm font-semibold text-blue-800 hover:bg-blue-50">
                          {t("wizard.edit")}<span className="sr-only"> — {t(labelKey[name])}</span>
                        </button>
                      </div>
                    );
                  })}
                </dl>
                <p className="text-sm text-slate-700">{t("wizard.review")}</p>
              </div>
            )}

            {submitError && <p role="alert" className="alert-error text-sm">{submitError}</p>}

            <div className="flex flex-col-reverse gap-3 border-t border-slate-200 pt-5 sm:flex-row sm:justify-between">
              {step > 0 ? (
                <button type="button" onClick={() => goTo(step - 1)} disabled={submitting} className="btn-secondary">{t("wizard.back")}</button>
              ) : <span className="hidden sm:block" />}
              <button type="submit" disabled={submitting} aria-busy={submitting} className="btn-primary">
                {step < steps.length - 1 ? (<>{t("wizard.next")}<ArrowIcon /></>) : submitting ? t("wizard.creating") : t("wizard.confirm")}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="space-y-4" aria-labelledby="documents-title">
        <div className="space-y-1">
          <h2 id="documents-title" className="text-xl font-bold tracking-tight text-slate-900">{t("home.documents.title")}</h2>
          <p className="text-sm text-slate-600">{t("home.documents.intro")}</p>
        </div>
        {createdId !== null && <FileUpload onUploaded={() => setLibraryKey((key) => key + 1)} />}
        <DocumentLibrary refreshKey={libraryKey} />
      </section>
    </div>
  );
}
