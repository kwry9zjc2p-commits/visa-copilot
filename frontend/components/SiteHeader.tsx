"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useLocale } from "../context/LocaleContext";

const navigation = [
  { href: "/", key: "nav.home" },
  { href: "/admin", key: "nav.admin" },
  { href: "/login", key: "nav.login" },
];

export function SiteHeader() {
  const pathname = usePathname();
  const { locale, setLocale, t } = useLocale();

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 py-3 sm:px-6">
        <Link href="/" className="group inline-flex items-center gap-3 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-blue-600 to-indigo-700 text-white shadow-sm" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" className="h-6 w-6" stroke="currentColor" strokeWidth="1.8">
              <path d="M5 4.5h9.5L19 9v10.5H5z" strokeLinejoin="round" />
              <path d="M14 4.5V9h5M8 13h8M8 16h5" strokeLinecap="round" strokeLinejoin="round" />
              <path d="m16.5 13.5 1 1 2-2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          <span className="leading-tight">
            <span className="block text-sm font-bold tracking-tight text-slate-900">Visa Copilot</span>
            <span className="hidden text-xs text-slate-500 sm:block">{t("nav.tagline")}</span>
          </span>
        </Link>

        <div className="flex min-w-0 flex-wrap items-center justify-end gap-2 sm:gap-4">
          <nav aria-label={t("nav.aria")} className="flex items-center gap-1">
            {navigation.map(({ href, key }) => {
              const active = href === "/" ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={`whitespace-nowrap rounded-lg px-2.5 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:px-3 ${active ? "bg-blue-50 text-blue-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-950"}`}
                >
                  {t(key)}
                </Link>
              );
            })}
          </nav>
          <label htmlFor="site-language" className="sr-only">{t("nav.language")}</label>
          <select
            id="site-language"
            value={locale}
            onChange={(event) => setLocale(event.target.value as "fr" | "ar" | "en")}
            className="max-w-[6rem] rounded-lg border border-slate-200 bg-white px-2 py-2 text-sm text-slate-700 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100 sm:max-w-none sm:px-3"
          >
            <option value="fr">Français</option>
            <option value="ar">العربية</option>
            <option value="en">English</option>
          </select>
        </div>
      </div>
    </header>
  );
}
