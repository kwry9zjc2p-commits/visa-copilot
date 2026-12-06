"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { DossierForm, initialValues, itemsPayload, type FormError } from "../../../components/DossierForm";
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

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Link href="/dossiers" className="link inline-flex min-h-11 items-center text-sm">{t("dossiers.detail.back")}</Link>
      <PageHeader title={t("dossiers.new.title")} intro={t("dossiers.new.intro")} />
      <section className="card">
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
    </div>
  );
}
