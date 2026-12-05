"use client";

import { useLocale } from "../context/LocaleContext";

export function SiteFooter() {
  const { t } = useLocale();
  return (
    <footer className="border-t border-slate-200 bg-white/80">
      <div className="mx-auto flex max-w-6xl flex-col gap-1 px-4 py-5 text-xs leading-relaxed text-slate-500 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <span>Visa Copilot · {new Date().getFullYear()}</span>
        <span>{t("footer.note")}</span>
      </div>
    </footer>
  );
}
