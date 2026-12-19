"use client";

import Link from "next/link";
import { useState } from "react";
import { usePathname } from "next/navigation";
import { useLocale } from "../context/LocaleContext";
import { useToast } from "../context/ToastContext";
import { logout } from "../lib/auth";
import { APP_NAME, type Locale } from "../lib/i18n";
import { Icon } from "./ui";

const primaryNavigation = [
  { href: "/", key: "nav.home", icon: "home" },
  { href: "/automations", key: "nav.automations", icon: "workflow" },
  { href: "/dossiers", key: "nav.dossiers", icon: "folder" },
  { href: "/approvals", key: "nav.approvals", icon: "check" },
  { href: "/documents", key: "nav.documents", icon: "document" },
] as const;

const secondaryNavigation = [
  { href: "/activity", key: "nav.activity", icon: "clock" },
  { href: "/admin", key: "nav.admin", icon: "shield" },
] as const;

function isCurrent(pathname: string, href: string) {
  return href === "/" ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
}

function MoreMenu({ pathname }: { pathname: string }) {
  const { t } = useLocale();
  const active = secondaryNavigation.some(({ href }) => isCurrent(pathname, href));

  return (
    <details
      key={pathname}
      className="relative"
      onKeyDown={(event) => {
        if (event.key === "Escape" && event.currentTarget.open) {
          event.preventDefault();
          event.currentTarget.open = false;
          event.currentTarget.querySelector("summary")?.focus();
        }
      }}
    >
      <summary className={`inline-flex min-h-11 cursor-pointer list-none items-center justify-center gap-1.5 rounded-full px-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-950 [&::-webkit-details-marker]:hidden ${active ? "bg-emerald-100 text-slate-950" : "text-slate-700 hover:bg-emerald-50 hover:text-slate-950"}`}>
        <Icon name="more" />
        <span>{t("nav.more")}</span>
      </summary>
      <div className="absolute end-0 top-full z-50 mt-2 w-56 rounded-2xl border border-[#e7e7df] bg-white p-2 shadow-xl">
        <ul className="space-y-1">
          {secondaryNavigation.map(({ href, key, icon }) => {
            const current = isCurrent(pathname, href);
            return (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={current ? "page" : undefined}
                  onClick={(event) => { const details = event.currentTarget.closest("details"); if (details) details.open = false; }}
                  className={`flex min-h-11 items-center gap-2 rounded-xl px-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-950 ${current ? "bg-emerald-100 text-slate-950" : "text-slate-700 hover:bg-emerald-50 hover:text-slate-950"}`}
                >
                  <Icon name={icon} />{t(key)}
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
    </details>
  );
}

function NavigationLink({ href, translationKey, icon, pathname, compact = false }: {
  href: string;
  translationKey: string;
  icon: "home" | "workflow" | "folder" | "check" | "document";
  pathname: string;
  compact?: boolean;
}) {
  const { t } = useLocale();
  const active = isCurrent(pathname, href);
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={compact
        ? `flex min-h-[56px] min-w-0 flex-col items-center justify-center gap-1 rounded-xl px-1 text-center text-[10px] font-medium leading-tight transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-950 ${active ? "bg-emerald-100 text-slate-950" : "text-slate-700 hover:bg-emerald-50"}`
        : `inline-flex min-h-11 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-950 ${active ? "bg-emerald-100 text-slate-950" : "text-slate-700 hover:bg-emerald-50 hover:text-slate-950"}`}
    >
      <Icon name={icon} className={compact ? "h-5 w-5" : "h-4 w-4"} />
      <span className={compact ? "line-clamp-2 max-w-full" : ""}>{t(translationKey)}</span>
    </Link>
  );
}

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
    <>
      <header className="sticky top-0 z-40 border-b border-[#e7e7df] bg-white/95 backdrop-blur supports-[backdrop-filter]:bg-white/90">
      <a href="#main-content" className="skip-link">{t("nav.skip")}</a>
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-3 gap-y-2 px-4 py-3 sm:px-6 lg:flex-nowrap">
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

        {!onAuthPage && (
          <nav aria-label={t("nav.aria")} className="order-3 hidden min-w-0 flex-1 items-center justify-center gap-1 lg:order-2 lg:flex">
            {primaryNavigation.map(({ href, key, icon }) => (
              <NavigationLink key={href} href={href} translationKey={key} icon={icon} pathname={pathname} />
            ))}
          </nav>
        )}

        <div className="order-2 flex shrink-0 items-center gap-1 sm:gap-2 lg:order-3">
          {!onAuthPage && <MoreMenu pathname={pathname} />}
          <label htmlFor="site-language" className="sr-only">{t("nav.language")}</label>
          <select
            id="site-language"
            value={locale}
            onChange={(event) => setLocale(event.target.value as Locale)}
            className="min-h-11 rounded-full border border-slate-300 bg-white px-2.5 text-sm text-slate-800 transition hover:border-slate-500 focus-visible:ring-2 focus-visible:ring-slate-950 sm:px-3"
          >
            <option value="fr" lang="fr">Français</option>
            <option value="ar" lang="ar">العربية</option>
            <option value="en" lang="en">English</option>
          </select>
          {!onAuthPage && (
            <button type="button" onClick={handleLogout} disabled={leaving} aria-busy={leaving} title={t("nav.logout")} className="inline-flex min-h-11 min-w-11 items-center justify-center gap-2 whitespace-nowrap rounded-full px-2.5 text-sm font-semibold text-slate-700 transition hover:bg-emerald-50 hover:text-slate-950 focus-visible:ring-2 focus-visible:ring-slate-950 disabled:opacity-60 sm:px-3">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-4 w-4 rtl:-scale-x-100" aria-hidden="true">
                <path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l5-5-5-5M15 12H4" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span className="sr-only sm:not-sr-only">{leaving ? t("nav.loggingOut") : t("nav.logout")}</span>
            </button>
          )}
        </div>
      </div>

      </header>
      {!onAuthPage && (
        <nav aria-label={t("nav.mobileAria")} className="fixed inset-x-0 bottom-0 z-50 border-t border-[#e7e7df] bg-white/95 px-1.5 pt-1.5 pb-[calc(0.375rem+env(safe-area-inset-bottom))] shadow-[0_-4px_16px_rgba(17,17,17,0.05)] backdrop-blur lg:hidden">
          <div className="mx-auto grid max-w-2xl grid-cols-5 gap-1">
            {primaryNavigation.map(({ href, key, icon }) => (
              <NavigationLink key={href} href={href} translationKey={key} icon={icon} pathname={pathname} compact />
            ))}
          </div>
        </nav>
      )}
    </>
  );
}
