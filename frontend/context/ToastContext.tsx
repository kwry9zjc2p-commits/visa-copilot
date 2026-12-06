"use client";
import { createContext, useCallback, useContext, useEffect, useRef, useState, ReactNode } from "react";
import { useOptionalLocale } from "./LocaleContext";

type ToastType = "success" | "error" | "info" | "warning";
type Toast = { message: string; type: ToastType; visible: boolean };
type ToastContextType = { showToast: (message: string, type: ToastType) => void; closeToast: () => void };

const ToastContext = createContext<ToastContextType | undefined>(undefined);

const tone: Record<ToastType, string> = {
  success: "bg-emerald-800",
  error: "bg-red-800",
  info: "bg-blue-800",
  warning: "bg-amber-800",
};

const icons: Record<ToastType, string> = {
  success: "M5 13l4 4L19 7",
  error: "M12 8v5m0 3h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z",
  info: "M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z",
  warning: "M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z",
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast>({ message: "", type: "success", visible: false });
  const timers = useRef<number[]>([]);
  const locale = useOptionalLocale();
  const closeLabel = locale ? locale.t("common.close") : "Fermer";

  const clearTimers = useCallback(() => {
    timers.current.forEach((id) => window.clearTimeout(id));
    timers.current = [];
  }, []);

  useEffect(() => clearTimers, [clearTimers]);

  const showToast = useCallback((message: string, type: ToastType) => {
    // A new toast cancels the previous timers so it is not hidden early.
    clearTimers();
    setToast({ message, type, visible: true });
    const duration = type === "error" ? 6000 : 2500;
    timers.current.push(
      window.setTimeout(() => setToast((current) => ({ ...current, visible: false })), duration),
      window.setTimeout(() => setToast({ message: "", type: "success", visible: false }), duration + 500),
    );
  }, [clearTimers]);

  const closeToast = useCallback(() => {
    clearTimers();
    setToast((current) => ({ ...current, visible: false }));
    timers.current.push(window.setTimeout(() => setToast({ message: "", type: "success", visible: false }), 500));
  }, [clearTimers]);

  return (
    <ToastContext.Provider value={{ showToast, closeToast }}>
      {children}
      {toast.message && (
        <div
          role={toast.type === "error" ? "alert" : "status"}
          aria-live={toast.type === "error" ? "assertive" : "polite"}
          aria-atomic="true"
          className={`fixed inset-x-4 bottom-4 z-50 flex items-start gap-3 rounded-xl p-4 text-sm text-white shadow-[0_10px_30px_-10px_rgba(15,23,42,0.5)] transition-all duration-500 sm:inset-x-auto sm:end-4 sm:max-w-md ${tone[toast.type]} ${toast.visible ? "translate-y-0 opacity-100" : "translate-y-4 opacity-0"}`}
        >
          <svg className="mt-0.5 h-5 w-5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d={icons[toast.type]} />
          </svg>
          <span className="flex-1 leading-relaxed">{toast.message}</span>
          <button type="button" onClick={closeToast} className="-m-1 rounded-md p-1 text-white hover:bg-white/15 focus-visible:ring-white focus-visible:ring-offset-0" aria-label={closeLabel}>
            <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
      )}
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}
