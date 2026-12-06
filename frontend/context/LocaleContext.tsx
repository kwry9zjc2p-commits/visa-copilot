"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode } from "react";
import { Locale, defaultLocale, t as translate, getDir, locales, intlLocale, TranslationVars } from "../lib/i18n";

type LocaleContextType = {
  locale: Locale;
  setLocale: (l: Locale) => void;
  t: (key: string, vars?: TranslationVars) => string;
  dir: "ltr" | "rtl";
  formatDate: (value: string) => string;
  formatDateTime: (value: string) => string;
  formatFileSize: (bytes: number) => string;
};

const LocaleContext = createContext<LocaleContextType | undefined>(undefined);
// Only the interface language is persisted. Never store credentials or documents in web storage.
const STORAGE_KEY = "vc_locale";

export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(defaultLocale);

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      if (stored && locales.includes(stored as Locale)) setLocaleState(stored as Locale);
    } catch { /* Le choix par défaut reste utilisable si le stockage est désactivé. */ }
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = getDir(locale);
  }, [locale]);

  const setLocale = useCallback((l: Locale) => {
    setLocaleState(l);
    try { window.localStorage.setItem(STORAGE_KEY, l); } catch { /* Le changement reste actif pour cette session. */ }
  }, []);

  const value = useMemo<LocaleContextType>(() => {
    const tag = intlLocale[locale];
    return {
      locale,
      setLocale,
      dir: getDir(locale),
      t: (key, vars) => translate(locale, key, vars),
      formatDate: (raw) => {
        const parsed = new Date(raw.includes("T") ? raw : raw.replace(" ", "T"));
        if (Number.isNaN(parsed.getTime())) return raw;
        return new Intl.DateTimeFormat(tag, { day: "numeric", month: "long", year: "numeric" }).format(parsed);
      },
      formatDateTime: (raw) => {
        const parsed = new Date(raw);
        if (Number.isNaN(parsed.getTime())) return raw;
        return new Intl.DateTimeFormat(tag, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(parsed);
      },
      formatFileSize: (bytes) => {
        const unit = bytes >= 1024 * 1024 ? "megabyte" : "kilobyte";
        const amount = unit === "megabyte" ? bytes / 1024 / 1024 : Math.max(bytes / 1024, 0.1);
        return new Intl.NumberFormat(tag, { style: "unit", unit, unitDisplay: "short", maximumFractionDigits: 1 }).format(amount);
      },
    };
  }, [locale, setLocale]);

  return (
    <LocaleContext.Provider value={value}>
      <div dir={value.dir} lang={locale}>{children}</div>
    </LocaleContext.Provider>
  );
}

export function useLocale() {
  const ctx = useContext(LocaleContext);
  if (!ctx) throw new Error("useLocale must be used within LocaleProvider");
  return ctx;
}

/** For shared primitives (toast, loader) that may render outside the provider in isolation. */
export function useOptionalLocale() {
  return useContext(LocaleContext);
}
