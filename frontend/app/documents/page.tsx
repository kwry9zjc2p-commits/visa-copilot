"use client";

import { useState } from "react";
import { DocumentLibrary } from "../../components/DocumentLibrary";
import { FileUpload } from "../../components/FileUpload";
import { PageHeader } from "../../components/ui";
import { useLocale } from "../../context/LocaleContext";

export default function DocumentsPage() {
  const { t } = useLocale();
  const [refreshKey, setRefreshKey] = useState(0);
  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="rounded-3xl border border-emerald-100 bg-gradient-to-br from-emerald-50 via-white to-slate-50 p-5 sm:p-7"><div className="mb-2 inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-white/80 px-3 py-1 text-xs font-semibold text-emerald-900"><span className="h-2 w-2 rounded-full bg-emerald-600" aria-hidden="true" />{t("documents.eyebrow")}</div><PageHeader title={t("documents.title")} intro={t("documents.intro")} /></div>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]"><div className="min-w-0"><FileUpload onUploaded={() => setRefreshKey((k) => k + 1)} onAnalyzed={() => setRefreshKey((k) => k + 1)} /></div><div className="min-w-0"><DocumentLibrary refreshKey={refreshKey} /></div></div>
    </div>
  );
}
