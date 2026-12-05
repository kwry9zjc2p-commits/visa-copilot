"use client";

import { useEffect, useRef, useState } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { useToast } from "../context/ToastContext";
import { useLocale } from "../context/LocaleContext";
import { Checklist } from "../components/Checklist";
import { FileUpload } from "../components/FileUpload";

export default function Home() {
  const [step, setStep] = useState(0);
  const [destination, setDestination] = useState("");
  const [purpose, setPurpose] = useState("");
  const [duration, setDuration] = useState("");
  const [nationality, setNationality] = useState("");
  const [residence, setResidence] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [createdId, setCreatedId] = useState<number | null>(null);
  const { showToast } = useToast();
  const { t, dir } = useLocale();
  const steps = [t("wizard.step1"), t("wizard.step2"), t("wizard.step3"), t("wizard.step4")];
  const wizardRef = useRef<HTMLElement>(null);
  const wizardTitleRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (step > 0) wizardTitleRef.current?.focus();
  }, [step]);

  function startNewApplication() {
    if (createdId !== null) {
      setCreatedId(null);
      setDestination("");
      setPurpose("");
      setDuration("");
      setNationality("");
      setResidence("");
    }
    setErrors({});
    setStep(0);
    window.setTimeout(() => {
      wizardRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      wizardTitleRef.current?.focus();
    }, 50);
  }

  function validate() {
    const nextErrors: Record<string, string> = {};
    if (step === 0 && !destination.trim()) nextErrors.destination = `${t("wizard.error.required")} ${t("wizard.destination").toLowerCase()}.`;
    if (step === 1) {
      if (!purpose.trim()) nextErrors.purpose = `${t("wizard.error.required")} ${t("wizard.purpose").toLowerCase()}.`;
      if (!duration.trim()) nextErrors.duration = `${t("wizard.error.required")} ${t("wizard.duration").toLowerCase()}.`;
    }
    if (step === 2) {
      if (!nationality.trim()) nextErrors.nationality = `${t("wizard.error.required")} ${t("wizard.nationality").toLowerCase()}.`;
      if (!residence.trim()) nextErrors.residence = `${t("wizard.error.required")} ${t("wizard.residence").toLowerCase()}.`;
    }
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  }

  function next() {
    if (validate()) setStep((current) => Math.min(current + 1, steps.length - 1));
  }

  function back() {
    setErrors({});
    setStep((current) => Math.max(current - 1, 0));
  }

  async function submit() {
    if (submitting) return;
    setSubmitting(true);
    try {
      const response = await authedFetch(`${API_URL}/api/visas/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          nationality: nationality.trim(),
          destination: destination.trim(),
          visa_type: "short_stay",
          purpose: purpose.trim(),
          duration: duration.trim(),
          residence_country: residence.trim(),
        }),
      });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data || typeof data.id !== "number") {
        throw new Error(t("wizard.error.submit"));
      }
      setCreatedId(data.id);
      showToast(t("home.created"), "success");
    } catch {
      showToast(t("wizard.error.submit"), "error");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6 sm:space-y-8">
      <section className="relative isolate overflow-hidden rounded-3xl bg-gradient-to-br from-slate-950 via-blue-950 to-indigo-900 px-6 py-8 text-white shadow-xl sm:px-10 sm:py-12" aria-labelledby="home-title">
        <div className="pointer-events-none absolute -right-16 -top-20 -z-10 h-72 w-72 rounded-full bg-blue-400/20 blur-3xl" />
        <div className="max-w-3xl">
          <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1.5 text-xs font-semibold tracking-wide text-blue-100 sm:text-sm">
            <span className="h-2 w-2 rounded-full bg-emerald-400" aria-hidden="true" />{t("home.eyebrow")}
          </p>
          <h1 id="home-title" className="max-w-2xl text-3xl font-bold leading-tight tracking-tight sm:text-4xl lg:text-5xl">{t("home.title")}</h1>
          <p className="mt-4 max-w-2xl text-base leading-7 text-blue-100 sm:text-lg">{t("home.subtitle")}</p>
          <button type="button" onClick={startNewApplication} className="mt-7 inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 font-semibold text-blue-950 shadow-lg transition hover:-translate-y-0.5 hover:bg-blue-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-blue-950">
            {createdId !== null ? t("home.cta.done") : t("home.cta")}
            <span aria-hidden="true">{dir === "rtl" ? "←" : "→"}</span>
          </button>
        </div>
        <div className="mt-9 grid max-w-3xl gap-3 border-t border-white/15 pt-5 text-sm sm:grid-cols-3">
          {[t("wizard.step1"), t("wizard.step2"), t("wizard.step3")].map((label, index) => (
            <div key={label} className="flex items-center gap-2 text-blue-100">
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-white/15 text-xs font-bold text-white">{index + 1}</span>{label}
            </div>
          ))}
        </div>
      </section>

      <section className="alert-warning" aria-labelledby="disclaimer-title">
        <h2 id="disclaimer-title" className="mb-2 font-semibold">{t("home.disclaimer.title")}</h2>
        <ul className="list-disc space-y-1 pl-5 text-sm leading-relaxed">
          <li>{t("home.disclaimer.1")}</li>
          <li>{t("home.disclaimer.2")}</li>
          <li>{t("home.disclaimer.3")}</li>
        </ul>
      </section>

      {createdId !== null && (
        <>
          <div className="flex flex-col gap-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-5 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-sm font-semibold text-emerald-900">{t("home.created")}</p>
              <p className="mt-1 text-sm text-emerald-800">{t("wizard.step4")} · #{createdId}</p>
            </div>
            <button type="button" onClick={startNewApplication} className="btn-secondary">{t("home.cta.done")}</button>
          </div>
          <Checklist applicationId={createdId} destination={destination} visaType="short_stay" />
          <section className="space-y-3">
            <FileUpload />
          </section>
        </>
      )}

      {!createdId && (
        <section ref={wizardRef} id="wizard" className="card scroll-mt-24 space-y-6" aria-labelledby="wizard-title">
          <div className="flex items-center gap-2">
            <div
              role="progressbar"
              aria-label={t("wizard.stepOf").replace("{current}", String(step + 1)).replace("{total}", String(steps.length))}
              aria-valuemin={1}
              aria-valuemax={steps.length}
              aria-valuenow={step + 1}
              className="flex gap-2"
            >
              {steps.map((label, index) => (
                <span
                  key={label}
                  aria-hidden="true"
                  className={`h-2.5 rounded-full transition-all ${index === step ? "w-8 bg-primary" : index < step ? "w-2.5 bg-primary" : "w-2.5 bg-slate-200"}`}
                />
              ))}
            </div>
            <span className="text-sm text-slate-500">{t("wizard.stepOf").replace("{current}", String(step + 1)).replace("{total}", String(steps.length))}</span>
          </div>
          <h2 ref={wizardTitleRef} tabIndex={-1} id="wizard-title" className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">{steps[step]}</h2>

          {step === 0 && (
            <div>
              <label htmlFor="destination" className="mb-1 block text-sm font-medium">{t("wizard.destination")}</label>
              <input id="destination" className="input" value={destination} onChange={(event) => setDestination(event.target.value)} placeholder={t("wizard.example.destination")} aria-invalid={Boolean(errors.destination)} aria-describedby={errors.destination ? "destination-error" : undefined} />
              {errors.destination && <p id="destination-error" role="alert" className="mt-1 text-sm text-danger">{errors.destination}</p>}
            </div>
          )}

          {step === 1 && (
            <div className="space-y-4">
              <div>
                <label htmlFor="purpose" className="mb-1 block text-sm font-medium">{t("wizard.purpose")}</label>
                <input id="purpose" className="input" value={purpose} onChange={(event) => setPurpose(event.target.value)} placeholder={t("wizard.example.purpose")} aria-invalid={Boolean(errors.purpose)} aria-describedby={errors.purpose ? "purpose-error" : undefined} />
                {errors.purpose && <p id="purpose-error" role="alert" className="mt-1 text-sm text-danger">{errors.purpose}</p>}
              </div>
              <div>
                <label htmlFor="duration" className="mb-1 block text-sm font-medium">{t("wizard.duration")}</label>
                <input id="duration" className="input" value={duration} onChange={(event) => setDuration(event.target.value)} placeholder={t("wizard.example.duration")} aria-invalid={Boolean(errors.duration)} aria-describedby={errors.duration ? "duration-error" : undefined} />
                {errors.duration && <p id="duration-error" role="alert" className="mt-1 text-sm text-danger">{errors.duration}</p>}
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <div>
                <label htmlFor="nationality" className="mb-1 block text-sm font-medium">{t("wizard.nationality")}</label>
                <input id="nationality" className="input" value={nationality} onChange={(event) => setNationality(event.target.value)} placeholder={t("wizard.example.nationality")} aria-invalid={Boolean(errors.nationality)} aria-describedby={errors.nationality ? "nationality-error" : undefined} />
                {errors.nationality && <p id="nationality-error" role="alert" className="mt-1 text-sm text-danger">{errors.nationality}</p>}
              </div>
              <div>
                <label htmlFor="residence" className="mb-1 block text-sm font-medium">{t("wizard.residence")}</label>
                <input id="residence" className="input" value={residence} onChange={(event) => setResidence(event.target.value)} placeholder={t("wizard.example.residence")} aria-invalid={Boolean(errors.residence)} aria-describedby={errors.residence ? "residence-error" : undefined} />
                {errors.residence && <p id="residence-error" role="alert" className="mt-1 text-sm text-danger">{errors.residence}</p>}
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-2">
              <p><strong>{t("wizard.destination")} :</strong> {destination}</p>
              <p><strong>{t("wizard.summary.purpose")} :</strong> {purpose}</p>
              <p><strong>{t("wizard.duration")} :</strong> {duration}</p>
              <p><strong>{t("wizard.nationality")} :</strong> {nationality}</p>
              <p><strong>{t("wizard.summary.residence")} :</strong> {residence}</p>
              <p className="text-sm text-slate-600">{t("wizard.review")}</p>
            </div>
          )}

          <div className="flex flex-col gap-3 sm:flex-row sm:justify-between">
            {step > 0 && <button type="button" onClick={back} className="btn-secondary">{t("wizard.back")}</button>}
            {step < steps.length - 1 && <button type="button" onClick={next} className="btn-primary">{t("wizard.next")}</button>}
            {step === steps.length - 1 && (
              <button type="button" onClick={submit} disabled={submitting} className="btn-primary">
                {submitting ? t("wizard.creating") : t("wizard.confirm")}
              </button>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
