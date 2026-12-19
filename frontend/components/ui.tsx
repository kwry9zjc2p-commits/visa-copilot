"use client";

import type { ReactNode } from "react";
import { useLocale } from "../context/LocaleContext";
import type { AutomationStatus } from "../lib/automations";

const STATUS_TONE: Record<AutomationStatus, string> = {
  draft: "bg-slate-100 text-slate-800",
  configured: "bg-amber-100 text-amber-900",
  tested: "bg-sky-100 text-sky-900",
  approved: "bg-indigo-100 text-indigo-900",
  active: "bg-emerald-100 text-emerald-900",
  paused: "bg-orange-100 text-orange-900",
};

export function StatusBadge({ status }: { status: AutomationStatus }) {
  const { t } = useLocale();
  return (
    <span className={`badge ${STATUS_TONE[status]}`}>
      {status === "active" && <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-emerald-600" />}
      {t(`status.${status}`)}
    </span>
  );
}

export function PageHeader({ title, intro, actions }: { title: string; intro?: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="max-w-2xl space-y-2">
        <h1 className="text-2xl font-semibold tracking-[-0.035em] text-slate-950 sm:text-3xl">{title}</h1>
        {intro && <p className="leading-relaxed text-slate-600">{intro}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const { t } = useLocale();
  return (
    <div role="alert" className="alert-error flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <p className="text-sm font-medium">{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary shrink-0 py-2 text-sm">{t("common.retry")}</button>
      )}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white px-5 py-8 text-center shadow-[0_1px_3px_rgba(17,17,17,0.03)]">
      <p className="font-semibold text-slate-900">{title}</p>
      {children && <div className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-slate-600">{children}</div>}
    </div>
  );
}

export function Icon({ name, className = "h-4 w-4" }: { name: "plus" | "arrow" | "check" | "shield" | "pause" | "play" | "alert" | "info" | "lock" | "trash" | "copy" | "home" | "workflow" | "folder" | "document" | "clock" | "more"; className?: string }) {
  const paths: Record<string, ReactNode> = {
    plus: <path d="M12 5v14M5 12h14" strokeLinecap="round" />,
    arrow: <path d="M5 12h14M13 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />,
    check: <path d="m5 12.5 4.5 4.5L19 7.5" strokeLinecap="round" strokeLinejoin="round" />,
    shield: <path d="M12 3 4.5 6v5.5c0 4.6 3.2 8.4 7.5 9.5 4.3-1.1 7.5-4.9 7.5-9.5V6L12 3Z" strokeLinejoin="round" />,
    pause: <path d="M9 6v12M15 6v12" strokeLinecap="round" />,
    play: <path d="M8 5.5v13l10-6.5-10-6.5Z" strokeLinejoin="round" />,
    alert: <><path d="M12 4 2.8 19.5h18.4L12 4Z" strokeLinejoin="round" /><path d="M12 10v4M12 17h.01" strokeLinecap="round" /></>,
    info: <><circle cx="12" cy="12" r="8.5" /><path d="M12 11v5M12 8h.01" strokeLinecap="round" /></>,
    lock: <><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" strokeLinecap="round" /></>,
    trash: <path d="M5 7h14M10 11v6M14 11v6M6.5 7l1 12h9l1-12M9.5 7V4.5h5V7" strokeLinecap="round" strokeLinejoin="round" />,
    copy: <><rect x="8.5" y="8.5" width="11" height="11" rx="2" /><path d="M15.5 8.5V6a1.5 1.5 0 0 0-1.5-1.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5" /></>,
    home: <><path d="m3.5 10 8.5-7 8.5 7" strokeLinecap="round" strokeLinejoin="round" /><path d="M5.5 9v11h13V9M9.5 20v-6h5v6" strokeLinecap="round" strokeLinejoin="round" /></>,
    workflow: <><rect x="3.5" y="4" width="6" height="5" rx="1.5" /><rect x="14.5" y="15" width="6" height="5" rx="1.5" /><path d="M9.5 6.5h3a2 2 0 0 1 2 2v6.5M14.5 17.5h-3a2 2 0 0 1-2-2V9" strokeLinecap="round" strokeLinejoin="round" /></>,
    folder: <path d="M3.5 7.5a2 2 0 0 1 2-2h5l2 2h5.5a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-12a2 2 0 0 1-2-2v-10Z" strokeLinejoin="round" />,
    document: <><path d="M7 3.5h7l4.5 4.5v12a1.5 1.5 0 0 1-1.5 1.5H7A1.5 1.5 0 0 1 5.5 20V5A1.5 1.5 0 0 1 7 3.5Z" strokeLinejoin="round" /><path d="M14 3.5V8h4.5M8.5 13h7M8.5 16.5h7" strokeLinecap="round" /></>,
    clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3.5 2" strokeLinecap="round" strokeLinejoin="round" /></>,
    more: <><circle cx="5" cy="12" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="19" cy="12" r="1" /></>,
  };
  const flip = name === "arrow" ? " rtl:-scale-x-100" : "";
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={`${className} shrink-0${flip}`} aria-hidden="true">
      {paths[name]}
    </svg>
  );
}
