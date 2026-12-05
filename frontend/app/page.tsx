"use client";

import { useState } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { useToast } from "../context/ToastContext";
import { useLocale } from "../context/LocaleContext";
import { Checklist } from "../components/Checklist";
import { FileUpload } from "../components/FileUpload";

const STEPS = ["Destination", "Motif et durée", "Nationalité et résidence", "Récapitulatif"];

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
  const { t } = useLocale();

  function validate() {
    const nextErrors: Record<string, string> = {};
    if (step === 0 && !destination.trim()) nextErrors.destination = "Veuillez indiquer la destination.";
    if (step === 1) {
      if (!purpose.trim()) nextErrors.purpose = "Veuillez indiquer le motif du séjour.";
      if (!duration.trim()) nextErrors.duration = "Veuillez indiquer la durée prévue.";
    }
    if (step === 2) {
      if (!nationality.trim()) nextErrors.nationality = "Veuillez indiquer votre nationalité.";
      if (!residence.trim()) nextErrors.residence = "Veuillez indiquer votre pays de résidence.";
    }
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  }

  function next() {
    if (validate()) setStep((current) => Math.min(current + 1, STEPS.length - 1));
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
        throw new Error("La création du dossier a échoué. Vérifiez la connexion puis réessayez.");
      }
      setCreatedId(data.id);
      showToast("Dossier créé", "success");
    } catch {
      showToast("Impossible de créer le dossier. Vérifiez la connexion puis réessayez.", "error");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-8">
      <section className="space-y-4 text-center">
        <h1 className="text-3xl font-bold text-gray-800">{t("home.title")}</h1>
        <p className="mx-auto max-w-xl text-gray-600">{t("home.subtitle")}</p>
        <button type="button" onClick={() => setStep(0)} className="btn-primary">
          {t("home.cta")}
        </button>
      </section>

      <section className="alert-warning" aria-labelledby="disclaimer-title">
        <h2 id="disclaimer-title" className="mb-2 font-semibold">{t("home.disclaimer.title")}</h2>
        <ul className="list-disc pl-5 text-sm">
          <li>{t("home.disclaimer.1")}</li>
          <li>{t("home.disclaimer.2")}</li>
          <li>{t("home.disclaimer.3")}</li>
        </ul>
      </section>

      {createdId !== null && (
        <>
          <Checklist applicationId={createdId} destination={destination} visaType="short_stay" />
          <section className="space-y-3">
            <p className="alert-warning text-sm">
              Import expérimental : les fichiers sont envoyés au backend et associés à votre compte, pas encore à ce dossier. N’utilisez que des documents fictifs tant que le stockage, la conservation et la suppression n’ont pas été vérifiés.
            </p>
            <FileUpload />
          </section>
        </>
      )}

      {!createdId && (
        <section className="card space-y-4" aria-labelledby="wizard-title">
          <div className="flex items-center gap-2">
            <div
              role="progressbar"
              aria-label={`Étape ${step + 1} sur ${STEPS.length}`}
              aria-valuemin={1}
              aria-valuemax={STEPS.length}
              aria-valuenow={step + 1}
              className="flex gap-2"
            >
              {STEPS.map((label, index) => (
                <span
                  key={label}
                  aria-hidden="true"
                  className={`h-3 w-3 rounded-full ${index <= step ? "bg-primary" : "bg-gray-300"}`}
                />
              ))}
            </div>
            <span className="text-sm text-gray-600">Étape {step + 1}/{STEPS.length}</span>
          </div>
          <h2 id="wizard-title" className="text-xl font-bold">{STEPS[step]}</h2>

          {step === 0 && (
            <div>
              <label htmlFor="destination" className="mb-1 block text-sm font-medium">{t("wizard.destination")}</label>
              <input id="destination" className="input" value={destination} onChange={(event) => setDestination(event.target.value)} placeholder="Ex. France" aria-invalid={Boolean(errors.destination)} aria-describedby={errors.destination ? "destination-error" : undefined} />
              {errors.destination && <p id="destination-error" role="alert" className="mt-1 text-sm text-danger">{errors.destination}</p>}
            </div>
          )}

          {step === 1 && (
            <div className="space-y-4">
              <div>
                <label htmlFor="purpose" className="mb-1 block text-sm font-medium">{t("wizard.purpose")}</label>
                <input id="purpose" className="input" value={purpose} onChange={(event) => setPurpose(event.target.value)} placeholder="Ex. tourisme" aria-invalid={Boolean(errors.purpose)} aria-describedby={errors.purpose ? "purpose-error" : undefined} />
                {errors.purpose && <p id="purpose-error" role="alert" className="mt-1 text-sm text-danger">{errors.purpose}</p>}
              </div>
              <div>
                <label htmlFor="duration" className="mb-1 block text-sm font-medium">{t("wizard.duration")}</label>
                <input id="duration" className="input" value={duration} onChange={(event) => setDuration(event.target.value)} placeholder="Ex. 15 jours" aria-invalid={Boolean(errors.duration)} aria-describedby={errors.duration ? "duration-error" : undefined} />
                {errors.duration && <p id="duration-error" role="alert" className="mt-1 text-sm text-danger">{errors.duration}</p>}
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <div>
                <label htmlFor="nationality" className="mb-1 block text-sm font-medium">{t("wizard.nationality")}</label>
                <input id="nationality" className="input" value={nationality} onChange={(event) => setNationality(event.target.value)} placeholder="Ex. Tunisienne" aria-invalid={Boolean(errors.nationality)} aria-describedby={errors.nationality ? "nationality-error" : undefined} />
                {errors.nationality && <p id="nationality-error" role="alert" className="mt-1 text-sm text-danger">{errors.nationality}</p>}
              </div>
              <div>
                <label htmlFor="residence" className="mb-1 block text-sm font-medium">{t("wizard.residence")}</label>
                <input id="residence" className="input" value={residence} onChange={(event) => setResidence(event.target.value)} placeholder="Ex. Tunisie" aria-invalid={Boolean(errors.residence)} aria-describedby={errors.residence ? "residence-error" : undefined} />
                {errors.residence && <p id="residence-error" role="alert" className="mt-1 text-sm text-danger">{errors.residence}</p>}
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-2">
              <p><strong>Destination :</strong> {destination}</p>
              <p><strong>Motif :</strong> {purpose}</p>
              <p><strong>Durée :</strong> {duration}</p>
              <p><strong>Nationalité :</strong> {nationality}</p>
              <p><strong>Résidence :</strong> {residence}</p>
              <p className="text-sm text-gray-600">Vérifiez les informations avant confirmation. Aucun verdict d’admissibilité n’est affiché.</p>
            </div>
          )}

          <div className="flex gap-3">
            {step > 0 && <button type="button" onClick={back} className="btn-secondary">{t("wizard.back")}</button>}
            {step < STEPS.length - 1 && <button type="button" onClick={next} className="btn-primary">{t("wizard.next")}</button>}
            {step === STEPS.length - 1 && (
              <button type="button" onClick={submit} disabled={submitting} className="btn-primary">
                {submitting ? "Création..." : "Confirmer et créer le dossier"}
              </button>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
