"use client";

import { useLocale } from "../context/LocaleContext";

export function SiteFooter() {
  const { t } = useLocale();
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto flex max-w-5xl flex-col gap-1.5 px-4 py-5 text-sm leading-relaxed text-slate-600 sm:px-6">
        <p className="font-medium text-slate-800">{t("footer.note")}</p>
        <p>{t("footer.official")} <span className="whitespace-nowrap">Visa Copilot · {new Date().getFullYear()}</span></p>
      </div>
    </footer>
  );
}
