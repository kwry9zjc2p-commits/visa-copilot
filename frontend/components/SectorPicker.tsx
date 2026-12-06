"use client";

import { FormEvent, useState } from "react";
import { useLocale } from "../context/LocaleContext";
import { useToast } from "../context/ToastContext";
import { api, post, SECTORS, type Sector } from "../lib/automations";
import { errorKeyForResult } from "../lib/errors";

const STATUS: Record<Sector, "available" | "limited" | "coming_soon"> = {
  exporter: "available",
  law_firm: "limited",
  agency: "coming_soon",
  other: "coming_soon",
};

export function sectorStatus(sector: Sector) {
  return STATUS[sector];
}

export function SectorPicker({ current, onSaved, onCancel }: { current: Sector | null; onSaved: (sector: Sector) => void; onCancel?: () => void }) {
  const { t } = useLocale();
  const { showToast } = useToast();
  const [value, setValue] = useState<Sector | "">(current ?? "");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!value) {
      setError(t("sectorPicker.error.required"));
      document.getElementById(`sector-${SECTORS[0]}`)?.focus();
      return;
    }
    setSaving(true);
    setError("");
    const result = await api<{ business_sector: Sector }>("/api/profile/sector", post({ business_sector: value }));
    setSaving(false);
    if (!result.ok) {
      setError(t(errorKeyForResult(result)));
      return;
    }
    showToast(t("sectorPicker.saved"), "success");
    onSaved(value);
  }

  return (
    <form onSubmit={submit} noValidate className="card space-y-5" aria-labelledby="sector-title">
      <div className="space-y-1.5">
        <h2 id="sector-title" className="text-xl font-bold text-slate-950">{t("sectorPicker.title")}</h2>
        <p className="text-sm leading-relaxed text-slate-600">{t("sectorPicker.intro")}</p>
      </div>
      <fieldset aria-describedby={error ? "sector-error" : undefined}>
        <legend className="sr-only">{t("sectorPicker.legend")}</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {SECTORS.map((sector) => {
            const status = STATUS[sector];
            const checked = value === sector;
            return (
              <label key={sector} htmlFor={`sector-${sector}`} className={`flex min-h-14 cursor-pointer items-start gap-3 rounded-xl border p-4 transition ${checked ? "border-blue-700 bg-blue-50 ring-1 ring-blue-700" : "border-slate-300 bg-white hover:border-slate-400"}`}>
                <input id={`sector-${sector}`} type="radio" name="sector" value={sector} checked={checked} onChange={() => { setValue(sector); setError(""); }} className="mt-1 h-4 w-4 accent-blue-700" />
                <span className="space-y-0.5">
                  <span className="block font-semibold text-slate-900">{t(`sector.${sector}`)}</span>
                  {status !== "available" && <span className="block text-sm text-slate-600">{t(`sector.status.${status}`)}</span>}
                </span>
              </label>
            );
          })}
        </div>
      </fieldset>
      {value && STATUS[value] === "coming_soon" && <p className="alert-warning text-sm">{t("sectorPicker.comingSoon")}</p>}
      {error && <p id="sector-error" role="alert" className="field-error">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={saving} aria-busy={saving} className="btn-primary">{saving ? t("sectorPicker.saving") : t("sectorPicker.save")}</button>
        {onCancel && <button type="button" onClick={onCancel} className="btn-secondary">{t("common.cancel")}</button>}
      </div>
    </form>
  );
}
