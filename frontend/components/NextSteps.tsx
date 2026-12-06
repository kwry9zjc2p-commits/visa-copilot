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
  if (count === "error") {
    // Never turn a failed request into "0": say it is unavailable and offer a retry.
    return (
      <li className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
        <span className="text-slate-700">{label} — <span className="font-medium text-red-800">{t("next.unavailable")}</span></span>
        <button type="button" className="link min-h-11" onClick={onRetry}>{t("common.retry")}</button>
      </li>
    );
  }
  if (count === null) {
    return <li className="py-3 text-sm text-slate-500" aria-busy="true">{label} — {t("common.loading")}</li>;
  }
  if (count === 0) return null;
  return (
    <li className="py-3">
      <Link href={href} className="group flex min-h-11 items-start justify-between gap-3 rounded-lg text-sm">
        <span className="min-w-0 space-y-1">
          {urgent && (
            <span className="badge badge-review"><Icon name="alert" className="h-3.5 w-3.5" />{t("next.urgent")}</span>
          )}
          <span className="block font-medium text-slate-900 group-hover:text-blue-800">{label} : {count}</span>
          {children}
        </span>
        <Icon name="arrow" className="mt-1 h-4 w-4 text-slate-500" />
      </Link>
    </li>
  );
}

/**
 * Dashboard "next steps": only real counts returned by the API. Each count is
 * loaded independently so one failure does not hide the others.
 */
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

  const toConfigure = automations.filter((a) => NEXT_STEP[a.status]);
  const allLoaded = typeof todo === "number" && typeof review === "number";
  const nothing = allLoaded && pending === 0 && todo === 0 && review === 0 && toConfigure.length === 0;

  return (
    <section aria-labelledby="next-title" className="card space-y-1">
      <h2 id="next-title" className="font-semibold text-slate-950">{t("next.title")}</h2>
      {nothing ? (
        <p className="py-2 text-sm text-slate-700">{t("next.none")}</p>
      ) : (
        <ul className="divide-y divide-slate-200">
          <Row href="/approvals" urgent label={t("next.pending")} count={pending} onRetry={() => undefined} />
          <Row href="/approvals?filter=todo" urgent label={t("next.todo")} count={todo} onRetry={loadTodo}>
            <span className="block text-slate-600">{t("next.todo.hint")}</span>
          </Row>
          <Row href="/dossiers?review=1" label={t("next.review")} count={review} onRetry={loadReview} />
          {toConfigure.length > 0 && (
            <li className="space-y-2 py-3 text-sm">
              <p className="font-medium text-slate-900">{t("next.configure")} : {toConfigure.length}</p>
              <ul className="space-y-1">
                {toConfigure.slice(0, 5).map((a) => (
                  <li key={a.id}>
                    <Link href={`/automations/${a.id}`} className="link inline-flex min-h-11 items-center" dir="auto">
                      {a.name} — {t(NEXT_STEP[a.status] as string)}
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
