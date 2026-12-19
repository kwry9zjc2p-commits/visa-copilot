"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useLocale } from "../context/LocaleContext";
import { api, type AutomationStatus, type AutomationSummary } from "../lib/automations";
import { Icon } from "./ui";

/** Count fetched from the API: `null` while loading, `"error"` when the request failed. */
type Count = number | null | "error";

const NEXT_STEP: Partial<Record<AutomationStatus, string>> = {
  draft: "next.step.rules",
  configured: "next.step.test",
  tested: "next.step.approve",
  approved: "next.step.activate",
};

function Row({ href, urgent, label, count, onRetry, children }: {
  href: string;
  urgent?: boolean;
  label: string;
  count: Count;
  onRetry: () => void;
  children?: React.ReactNode;
}) {
  const { t } = useLocale();
  const cardClass = "flex min-h-[76px] items-center justify-between gap-3 rounded-xl border border-[#e7e7df] bg-white px-4 py-3 transition hover:border-slate-400 hover:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-950";
  if (count === "error") {
    return (
      <li className={`${cardClass} flex-wrap`}>
        <span className="min-w-0 text-sm text-slate-700">{label} — <span className="font-medium text-red-800">{t("next.unavailable")}</span></span>
        <button type="button" className="link min-h-11 shrink-0" onClick={onRetry}>{t("common.retry")}</button>
      </li>
    );
  }
  if (count === null) {
    return <li className={`${cardClass} text-sm text-slate-500`} aria-busy="true">{label} — {t("common.loading")}</li>;
  }
  if (count === 0) return null;
  return (
    <li>
      <Link href={href} className={`group ${cardClass}`}>
        <span className="min-w-0 space-y-1">
          {urgent && <span className="badge badge-review"><Icon name="alert" className="h-3.5 w-3.5" />{t("next.urgent")}</span>}
          <span className="block font-medium text-slate-900 group-hover:text-blue-800">{label} : {count}</span>
          {children && <span className="block text-sm leading-relaxed text-slate-600">{children}</span>}
        </span>
        <Icon name="arrow" className="h-4 w-4 text-slate-500" />
      </Link>
    </li>
  );
}

/** Priority panel: counts are always sourced from existing API responses. */
export function NextSteps({ automations, pending }: { automations: AutomationSummary[]; pending: number }) {
  const { t } = useLocale();
  const [todo, setTodo] = useState<Count>(null);
  const [review, setReview] = useState<Count>(null);

  const loadTodo = useCallback(async () => {
    setTodo(null);
    const result = await api<unknown[]>("/api/actions?status=todo");
    setTodo(result.ok && Array.isArray(result.data) ? result.data.length : "error");
  }, []);
  const loadReview = useCallback(async () => {
    setReview(null);
    const result = await api<{ total: number }>("/api/dossiers?review=true&page_size=1");
    setReview(result.ok && typeof result.data?.total === "number" ? result.data.total : "error");
  }, []);

  useEffect(() => { void loadTodo(); void loadReview(); }, [loadTodo, loadReview]);

  const toConfigure = automations.filter((automation) => NEXT_STEP[automation.status]);
  const allLoaded = typeof todo === "number" && typeof review === "number";
  const nothing = allLoaded && pending === 0 && todo === 0 && review === 0 && toConfigure.length === 0;

  return (
    <section aria-labelledby="next-title" className="card space-y-4">
      <h2 id="next-title" className="text-lg font-semibold text-slate-950">{t("next.title")}</h2>
      {nothing ? (
        <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-4 text-sm font-medium text-emerald-950">{t("next.none")}</p>
      ) : (
        <ul className="grid gap-2 sm:grid-cols-2">
          <Row href="/approvals" urgent label={t("next.pending")} count={pending} onRetry={() => undefined} />
          <Row href="/approvals?filter=todo" urgent label={t("next.todo")} count={todo} onRetry={loadTodo}>
            {t("next.todo.hint")}
          </Row>
          <Row href="/dossiers?review=1" label={t("next.review")} count={review} onRetry={loadReview} />
          {toConfigure.length > 0 && (
            <li className="min-w-0 rounded-xl border border-[#e7e7df] bg-white px-4 py-3">
              <p className="font-medium text-slate-900">{t("next.configure")} : {toConfigure.length}</p>
              <ul className="mt-1 divide-y divide-slate-100">
                {toConfigure.slice(0, 5).map((automation) => (
                  <li key={automation.id}>
                    <Link href={`/automations/${automation.id}`} className="link inline-flex min-h-11 max-w-full items-center gap-1 text-sm" dir="auto">
                      <span className="truncate">{automation.name}</span><span className="shrink-0">— {t(NEXT_STEP[automation.status] as string)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </li>
          )}
        </ul>
      )}
    </section>
  );
}
