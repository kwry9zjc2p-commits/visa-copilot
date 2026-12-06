"use client";

import { useOptionalLocale } from "../context/LocaleContext";

export function Loader({ label }: { label?: string }) {
  const locale = useOptionalLocale();
  const text = label ?? (locale ? locale.t("common.loading") : "Chargement…");
  return (
    <div role="status" aria-live="polite" className="flex items-center justify-center gap-3 p-6 text-sm text-slate-600">
      <span aria-hidden="true" className="h-5 w-5 animate-spin rounded-full border-2 border-slate-200 border-t-primary" />
      <span>{text}</span>
    </div>
  );
}
