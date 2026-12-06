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
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title={t("documents.title")} intro={t("documents.intro")} />
      <FileUpload onUploaded={() => setRefreshKey((k) => k + 1)} onAnalyzed={() => setRefreshKey((k) => k + 1)} />
      <DocumentLibrary refreshKey={refreshKey} />
    </div>
  );
}
