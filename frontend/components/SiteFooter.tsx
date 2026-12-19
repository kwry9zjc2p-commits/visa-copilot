"use client";

import { useLocale } from "../context/LocaleContext";
import { APP_NAME } from "../lib/i18n";

export function SiteFooter() {
  const { t } = useLocale();
  return (
    <footer className="border-t border-[#e7e7df] bg-white pb-[calc(4rem+env(safe-area-inset-bottom))] lg:pb-0">
      <div className="mx-auto flex max-w-6xl flex-col gap-1.5 px-4 py-5 text-sm leading-relaxed text-slate-600 sm:px-6">
        <p className="font-medium text-slate-800">{t("footer.note")}</p>
        <p>{t("footer.integrations")} <span className="whitespace-nowrap">{APP_NAME} · {new Date().getFullYear()}</span></p>
      </div>
    </footer>
  );
}
