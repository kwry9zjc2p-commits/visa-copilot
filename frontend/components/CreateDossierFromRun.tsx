"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useLocale } from "../context/LocaleContext";
import { api, post } from "../lib/automations";
import { errorKeyForResult } from "../lib/errors";

/** Turns a stored run result into a dossier; extracted values stay marked as "analysed text". */
export function CreateDossierFromRun({ runId }: { runId: number }) {
  const { t, locale } = useLocale();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function create() {
    setBusy(true);
    setError("");
    const result = await api<{ id: number }>(`/api/dossiers/from-run?lang=${locale}`, post({ run_id: runId }));
    if (!result.ok) {
      setBusy(false);
      setError(result.status === 0 || result.status >= 500 ? t("dossiers.new.fromRun.error") : t(errorKeyForResult(result)));
      return;
    }
    router.push(`/dossiers/${result.data.id}`);
  }

  return (
    <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4">
      <p id={`from-run-hint-${runId}`} className="field-hint">{t("dossiers.new.fromRun.hint")}</p>
      <button type="button" className="btn-secondary" onClick={create} disabled={busy} aria-busy={busy} aria-describedby={`from-run-hint-${runId}`}>
        {busy ? t("dossiers.new.fromRun.busy") : t("dossiers.new.fromRun")}
      </button>
      {error && <p role="alert" className="field-error">{error}</p>}
    </div>
  );
}
