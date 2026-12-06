"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { DossierForm, initialValues, itemsPayload, type FormError } from "../../../components/DossierForm";
import { PasteOrderText } from "../../../components/PasteOrderText";
import { PageHeader } from "../../../components/ui";
import { useLocale } from "../../../context/LocaleContext";
import { useToast } from "../../../context/ToastContext";
import { api, post } from "../../../lib/automations";
import type { Dossier } from "../../../lib/dossiers";

export default function NewDossierPage() {
  const { t, locale } = useLocale();
  const { showToast } = useToast();
  const router = useRouter();
  const [error, setError] = useState<FormError | null>(null);
  const [mode, setMode] = useState<"paste" | "manual">("paste");

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Link href="/dossiers" className="link inline-flex min-h-11 items-center text-sm">{t("dossiers.detail.back")}</Link>
      <PageHeader title={t("dossiers.new.title")} intro={t("dossiers.new.intro")} />
      <fieldset className="card space-y-3">
        <legend className="sr-only">{t("orders.new.mode")}</legend>
        <p aria-hidden="true" className="text-sm font-semibold text-slate-900">{t("orders.new.mode")}</p>
        <div className="grid gap-2 sm:grid-cols-2">
          {(["paste", "manual"] as const).map((m) => (
            <label key={m} className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border p-3 text-sm font-medium ${mode === m ? "border-blue-600 bg-blue-50 text-blue-950" : "border-slate-300 text-slate-800"}`}>
              <input type="radio" name="create-mode" value={m} checked={mode === m} onChange={() => setMode(m)} className="h-4 w-4" />
              {t(`orders.new.mode.${m}`)}
            </label>
          ))}
        </div>
      </fieldset>
      {mode === "paste" ? (
        <section className="card" aria-label={t("orders.new.mode.paste")}>
          <PasteOrderText onDone={(result) => {
            showToast(t("orders.paste.created"), "success");
            router.push(`/dossiers/${result.dossier.id}`);
          }} />
        </section>
      ) : (
      <section className="card" aria-label={t("orders.new.mode.manual")}>
        <DossierForm
          initial={initialValues()}
          submitLabel={t("dossiers.new.submit")}
          busyLabel={t("dossiers.new.creating")}
          error={error}
          onSubmit={async (values) => {
            setError(null);
            const fields = Object.fromEntries(Object.entries(values.fields).filter(([, v]) => v.trim()));
            const result = await api<Dossier>("/api/dossiers", post({ kind: values.kind, status: values.status, fields, items: itemsPayload(values.items) }), locale);
            if (!result.ok) { setError(result); return; }
            showToast(t("dossiers.new.created"), "success");
            router.push(`/dossiers/${result.data.id}`);
          }}
        />
      </section>
      )}
    </div>
  );
}
