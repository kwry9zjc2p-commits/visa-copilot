"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ErrorState, EmptyState, Icon, PageHeader, StatusBadge } from "../../components/ui";
import { Loader } from "../../components/Loader";
import { useLocale } from "../../context/LocaleContext";
import { useToast } from "../../context/ToastContext";
import { api, post, type AutomationStatus, type AutomationSummary } from "../../lib/automations";
import { errorKeyForResult } from "../../lib/errors";

type Filter = "all" | "setup" | "active" | "paused";
type State = { phase: "loading" } | { phase: "error"; message: string } | { phase: "ready"; automations: AutomationSummary[] };
const FILTERS: Filter[] = ["all", "setup", "active", "paused"];
const SETUP_STATUSES: AutomationStatus[] = ["draft", "configured", "tested", "approved"];

function inFilter(automation: AutomationSummary, filter: Filter) {
  if (filter === "all") return true;
  if (filter === "setup") return SETUP_STATUSES.includes(automation.status);
  return automation.status === filter;
}

export default function AutomationListPage() {
  const { t, locale, dir, formatDate } = useLocale();
  const { showToast } = useToast();
  const [state, setState] = useState<State>({ phase: "loading" });
  const [filter, setFilter] = useState<Filter>("all");
  const [confirmPause, setConfirmPause] = useState(false);
  const [pausing, setPausing] = useState(false);
  const tabRefs = useRef<Partial<Record<Filter, HTMLButtonElement | null>>>({});

  const load = useCallback(async () => {
    setState({ phase: "loading" });
    const result = await api<AutomationSummary[]>("/api/automations", {}, locale);
    if (!result.ok || !Array.isArray(result.data)) {
      setState({ phase: "error", message: result.ok ? t("dashboard.error") : result.status !== 0 && result.status < 500 ? t(errorKeyForResult(result)) : t("dashboard.error") });
      return;
    }
    setState({ phase: "ready", automations: result.data });
  }, [locale, t]);

  useEffect(() => { void load(); }, [load]);

  const automations = state.phase === "ready" ? state.automations : [];
  const activeCount = automations.filter((automation) => automation.status === "active").length;
  const filtered = useMemo(() => automations.filter((automation) => inFilter(automation, filter)), [automations, filter]);
  const counts: Record<Filter, number> = {
    all: automations.length,
    setup: automations.filter((automation) => SETUP_STATUSES.includes(automation.status)).length,
    active: activeCount,
    paused: automations.filter((automation) => automation.status === "paused").length,
  };

  async function pauseAll() {
    setPausing(true);
    const result = await api<{ paused: number }>("/api/automations/pause-all", post());
    setPausing(false);
    setConfirmPause(false);
    if (!result.ok) {
      showToast(t(errorKeyForResult(result)), "error");
      return;
    }
    showToast(t("dashboard.kill.done", { count: result.data.paused }), "success");
    void load();
  }

  function onTabKeyDown(event: React.KeyboardEvent<HTMLButtonElement>, index: number) {
    let nextIndex: number | null = null;
    const visualDirection = dir === "rtl" ? -1 : 1;
    if (event.key === "ArrowRight") nextIndex = (index + visualDirection + FILTERS.length) % FILTERS.length;
    if (event.key === "ArrowLeft") nextIndex = (index - visualDirection + FILTERS.length) % FILTERS.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = FILTERS.length - 1;
    if (nextIndex === null) return;
    event.preventDefault();
    const nextFilter = FILTERS[nextIndex];
    setFilter(nextFilter);
    tabRefs.current[nextFilter]?.focus();
  }

  if (state.phase === "loading") return <Loader />;
  if (state.phase === "error") return <ErrorState message={state.message} onRetry={load} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("automations.title")}
        intro={t("automations.intro")}
        actions={<Link href="/automations/new" className="btn-primary inline-flex items-center gap-2"><Icon name="plus" />{t("automations.new")}</Link>}
      />

      {activeCount > 0 && (
        <section aria-labelledby="automation-pause-title" className="card flex flex-col gap-3 border-red-200 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <h2 id="automation-pause-title" className="flex items-center gap-2 font-semibold text-slate-950"><Icon name="pause" />{t("dashboard.kill.title")}</h2>
            <p className="text-sm text-slate-700">{t("dashboard.kill.text")}</p>
          </div>
          {confirmPause ? (
            <div role="alertdialog" aria-labelledby="pause-confirm-title" className="space-y-3 rounded-xl bg-red-50 p-3 sm:max-w-sm">
              <p id="pause-confirm-title" className="text-sm font-medium text-red-950">{t("dashboard.kill.confirm")}</p>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={pauseAll} disabled={pausing} aria-busy={pausing} className="btn-danger py-2 text-sm">{t("dashboard.kill.yes")}</button>
                <button type="button" onClick={() => setConfirmPause(false)} className="btn-secondary py-2 text-sm">{t("common.cancel")}</button>
              </div>
            </div>
          ) : (
            <button type="button" onClick={() => setConfirmPause(true)} className="btn-ghost-danger shrink-0">{t("dashboard.kill.button")}</button>
          )}
        </section>
      )}

      {automations.length === 0 ? (
        <EmptyState title={t("automations.empty.title")}>
          <p>{t("automations.empty.text")}</p>
          <Link href="/automations/new" className="btn-secondary mt-4 inline-flex items-center gap-2">{t("automations.new")}<Icon name="arrow" /></Link>
        </EmptyState>
      ) : (
        <>
          <div role="tablist" aria-label={t("automations.filter.label")} className="flex flex-wrap gap-2">
            {FILTERS.map((item, index) => (
              <button
                key={item}
                ref={(element) => { tabRefs.current[item] = element; }}
                type="button"
                role="tab"
                id={`automation-tab-${item}`}
                aria-selected={filter === item}
                aria-controls="automation-results"
                tabIndex={filter === item ? 0 : -1}
                onClick={() => setFilter(item)}
                onKeyDown={(event) => onTabKeyDown(event, index)}
                className={`inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-950 ${filter === item ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white text-slate-700 hover:border-slate-500 hover:bg-emerald-50"}`}
              >
                {t(`automations.filter.${item}`)}<span className={`rounded-full px-1.5 text-xs ${filter === item ? "bg-white/15 text-white" : "bg-slate-100 text-slate-700"}`}>{t("automations.count", { count: counts[item] })}</span>
              </button>
            ))}
          </div>

          <section id="automation-results" role="tabpanel" aria-labelledby={`automation-tab-${filter}`} tabIndex={0} className="space-y-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-950">
            {filtered.length === 0 ? (
              <EmptyState title={t("automations.empty.filtered")} />
            ) : (
              <ul className="space-y-3">
                {filtered.map((automation) => (
                  <li key={automation.id}>
                    <Link href={`/automations/${automation.id}`} className="card group flex min-h-[76px] flex-col gap-3 transition hover:border-slate-400 hover:shadow-md sm:flex-row sm:items-center sm:justify-between">
                      <span className="min-w-0 space-y-1">
                        <span className="block truncate font-semibold text-slate-950 group-hover:text-blue-800" dir="auto">{automation.name}</span>
                        <span className="block text-sm text-slate-600">{automation.template.title}{automation.trigger && <> · {t(`mode.${automation.trigger.mode}`)}</>}{automation.updated_at && <> · {t("dashboard.item.updated", { date: formatDate(automation.updated_at) })}</>}</span>
                      </span>
                      <span className="flex shrink-0 flex-wrap items-center gap-2">
                        {automation.pending_actions > 0 && <span className="badge badge-review">{t("dashboard.item.pending", { count: automation.pending_actions })}</span>}
                        <StatusBadge status={automation.status} />
                        <Icon name="arrow" className="h-4 w-4 text-slate-400" />
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}
