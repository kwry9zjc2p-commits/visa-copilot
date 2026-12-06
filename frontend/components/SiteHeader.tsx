"use client";

import Link from "next/link";
import { useState } from "react";
import { usePathname } from "next/navigation";
import { useLocale } from "../context/LocaleContext";
import { useToast } from "../context/ToastContext";
import { logout } from "../lib/auth";
import { APP_NAME, type Locale } from "../lib/i18n";

const navigation = [
  { href: "/", key: "nav.home" },
  { href: "/dossiers", key: "nav.dossiers" },
  { href: "/approvals", key: "nav.approvals" },
  { href: "/activity", key: "nav.activity" },
  { href: "/documents", key: "nav.documents" },
  { href: "/admin", key: "nav.admin" },
];

export function SiteHeader() {
  const pathname = usePathname() ?? "/";
  const { locale, setLocale, t } = useLocale();
  const { showToast } = useToast();
  const [leaving, setLeaving] = useState(false);
  // The middleware only lets authenticated sessions reach pages other than /login,
  // so the session controls are shown everywhere except on the sign-in screen.
  const onAuthPage = pathname.startsWith("/login");

  async function handleLogout() {
    if (leaving) return;
    setLeaving(true);
    try {
      const ok = await logout();
      if (!ok) throw new Error("logout_failed");
      // Full navigation drops any in-memory state (form values, analysis results).
      window.location.assign("/login");
    } catch {
      showToast(t("nav.logoutError"), "error");
      setLeaving(false);
    }
  }

  return (
    <header className="sticky top-0 z-40 border-b border-[#e7e7df] bg-white/95 backdrop-blur supports-[backdrop-filter]:bg-white/90">
      <a href="#main-content" className="skip-link">{t("nav.skip")}</a>
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3 sm:px-6 lg:flex-nowrap">
        <Link href="/" className="inline-flex shrink-0 items-center gap-3 rounded-xl">
          <span className="grid h-10 w-10 place-items-center rounded-[14px] bg-primary text-white" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" className="h-6 w-6" stroke="currentColor" strokeWidth="1.8">
              <path d="M4 7h6M14 7h6M4 17h6M14 17h6" strokeLinecap="round" />
              <circle cx="12" cy="7" r="2" /><circle cx="12" cy="17" r="2" /><path d="M12 9v6" strokeLinecap="round" />
            </svg>
          </span>
          <span className="leading-tight">
            <span className="block text-base font-bold tracking-tight text-slate-950">{APP_NAME}</span>
            <span className="hidden text-xs text-slate-600 sm:block lg:hidden">{t("nav.tagline")}</span>
          </span>
        </Link>

        <div className="flex shrink-0 items-center gap-1 sm:gap-2 lg:order-3">
          <label htmlFor="site-language" className="sr-only">{t("nav.language")}</label>
          <select
            id="site-language"
            value={locale}
            onChange={(event) => setLocale(event.target.value as Locale)}
            className="min-h-11 rounded-full border border-slate-300 bg-white px-3 text-sm text-slate-800 transition hover:border-slate-500 focus-visible:ring-2 focus-visible:ring-slate-950"
          >
            <option value="fr" lang="fr">Français</option>
            <option value="ar" lang="ar">العربية</option>
            <option value="en" lang="en">English</option>
          </select>
          {!onAuthPage && (
            <button type="button" onClick={handleLogout} disabled={leaving} aria-busy={leaving} title={t("nav.logout")} className="inline-flex min-h-11 min-w-11 items-center justify-center gap-2 whitespace-nowrap rounded-full px-3 text-sm font-semibold text-slate-700 transition hover:bg-emerald-50 hover:text-slate-950 disabled:opacity-60">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-4 w-4 rtl:-scale-x-100" aria-hidden="true">
                <path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l5-5-5-5M15 12H4" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span className="sr-only sm:not-sr-only">{leaving ? t("nav.loggingOut") : t("nav.logout")}</span>
            </button>
          )}
        </div>

        {!onAuthPage && (
          <nav aria-label={t("nav.aria")} className="-mx-4 flex w-full items-center gap-1 overflow-x-auto px-4 lg:order-2 lg:mx-0 lg:w-auto lg:flex-1 lg:justify-end lg:px-0">
            {navigation.map(({ href, key }) => {
              const active = href === "/" ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={`inline-flex min-h-11 items-center whitespace-nowrap rounded-full px-3 text-sm font-medium transition-colors ${active ? "bg-emerald-100 text-slate-950" : "text-slate-700 hover:bg-emerald-50 hover:text-slate-950"}`}
                >
                  {t(key)}
                </Link>
              );
            })}
          </nav>
        )}
      </div>
    </header>
  );
}
