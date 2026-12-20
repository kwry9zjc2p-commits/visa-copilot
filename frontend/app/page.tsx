"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Loader } from "../components/Loader";
import { NextSteps } from "../components/NextSteps";
import { SectorPicker } from "../components/SectorPicker";
import { EmptyState, ErrorState, Icon, PageHeader, StatusBadge } from "../components/ui";
import { useLocale } from "../context/LocaleContext";
import { api, type AutomationSummary, type Catalog, type Profile, type Sector } from "../lib/automations";
import { errorKeyForResult } from "../lib/errors";

type State =
  | { phase: "loading" }
  | { phase: "error"; message: string }
  | { phase: "ready"; profile: Profile; catalog: Catalog; automations: AutomationSummary[]; pending: number };

export default function DashboardPage() {
  const { t, locale, formatDate } = useLocale();
  const [state, setState] = useState<State>({ phase: "loading" });
  const [changingSector, setChangingSector] = useState(false);

  const load = useCallback(async () => {
    setState({ phase: "loading" });
    const [profile, catalog, automations, actions] = await Promise.all([
      api<Profile>("/api/profile"),
      api<Catalog>("/api/catalog", {}, locale),
      api<AutomationSummary[]>("/api/automations", {}, locale),
      api<unknown[]>("/api/actions?status=pending"),
    ]);
    if (!profile.ok || !catalog.ok || !automations.ok || !actions.ok) {
      const failed = [profile, catalog, automations, actions].find((result) => !result.ok);
      setState({ phase: "error", message: failed && !failed.ok && failed.status !== 0 && failed.status < 500 ? t(errorKeyForResult(failed)) : t("dashboard.error") });
      return;
    }
    setState({ phase: "ready", profile: profile.data, catalog: catalog.data, automations: automations.data, pending: actions.data.length });
  }, [locale, t]);

  useEffect(() => { void load(); }, [load]);

  if (state.phase === "loading") return <Loader />;
  if (state.phase === "error") return <ErrorState message={state.message} onRetry={load} />;

  const { profile, catalog, automations, pending } = state;
  const sector = profile.business_sector;
  if (!sector || changingSector) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <PageHeader title={t("overview.title")} intro={t("overview.subtitle")} />
        <SectorPicker
          current={sector}
          onSaved={(_value: Sector) => { setChangingSector(false); void load(); }}
          onCancel={sector ? () => setChangingSector(false) : undefined}
        />
      </div>
    );
  }

  const sectorInfo = catalog.sectors.find((item) => item.id === sector);
  const orderedAutomations = [...automations].sort((a, b) => {
    const time = (item: AutomationSummary) => Date.parse(item.updated_at ?? item.created_at ?? "") || 0;
    return time(b) - time(a);
  });
  const visibleAutomations = orderedAutomations.slice(0, 3);
  const activeAutomations = automations.filter((item) => item.status === "active").length;

  return (
    <div className="space-y-7">
      <section className="relative isolate overflow-hidden rounded-3xl border border-[#e7e7df] bg-white p-5 shadow-[0_2px_12px_rgba(17,17,17,0.04)] sm:p-7">
        <div aria-hidden="true" className="pointer-events-none absolute -end-16 -top-24 -z-10 h-64 w-64 rounded-full bg-emerald-100/70 blur-3xl" />
        <div className="relative flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
          <div className="min-w-0 space-y-3">
            <p className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-emerald-800">
              <span aria-hidden="true" className="h-2 w-2 rounded-full bg-emerald-600" />
              {t("overview.snapshot.eyebrow")}
            </p>
            <div className="space-y-2">
              <h1 className="text-2xl font-semibold tracking-[-0.035em] text-slate-950 sm:text-3xl">{t("overview.title")}</h1>
              <p className="max-w-2xl leading-relaxed text-slate-600">{t("overview.subtitle")}</p>
            </div>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-slate-700">
              <span className="badge bg-emerald-50 text-emerald-900">{t("sectorPicker.current", { sector: t(`sector.${sector}`) })}</span>
              {sectorInfo && sectorInfo.status !== "available" && <span className="badge bg-slate-100 text-slate-800">{t(`sector.status.${sectorInfo.status}`)}</span>}
              <button type="button" className="link min-h-11 px-1" onClick={() => setChangingSector(true)}>{t("sectorPicker.change")}</button>
            </div>
          </div>
          <Link href="/automations/new" className="btn-primary inline-flex w-full shrink-0 items-center gap-2 sm:w-auto">
            <Icon name="plus" />{t("overview.newAutomation")}
          </Link>
        </div>
      </section>

      <section aria-labelledby="overview-snapshot-title" className="grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
        <h2 id="overview-snapshot-title" className="sr-only">{t("overview.snapshot.eyebrow")}</h2>
        <article className="min-h-32 rounded-2xl border border-[#e7e7df] bg-white p-4 shadow-[0_1px_3px_rgba(17,17,17,0.04)] sm:min-h-36 sm:p-5">
          <div className="flex items-start justify-between gap-2">
            <h3 className="text-sm font-semibold leading-snug text-slate-700">{t("overview.snapshot.total")}</h3>
            <span aria-hidden="true" className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-slate-100 text-slate-700"><Icon name="workflow" /></span>
          </div>
          <p className="mt-2 text-3xl font-semibold tabular-nums tracking-tight text-slate-950">{automations.length}</p>
          <p className="mt-1 text-xs leading-relaxed text-slate-600 sm:text-sm">{t("overview.snapshot.totalHint")}</p>
        </article>
        <article className="min-h-32 rounded-2xl border border-[#e7e7df] bg-white p-4 shadow-[0_1px_3px_rgba(17,17,17,0.04)] sm:min-h-36 sm:p-5">
          <div className="flex items-start justify-between gap-2">
            <h3 className="text-sm font-semibold leading-snug text-slate-700">{t("overview.snapshot.active")}</h3>
            <span aria-hidden="true" className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-emerald-50 text-emerald-800"><Icon name="play" /></span>
          </div>
          <p className="mt-2 text-3xl font-semibold tabular-nums tracking-tight text-slate-950">{activeAutomations}</p>
          <p className="mt-1 text-xs leading-relaxed text-slate-600 sm:text-sm">{t("overview.snapshot.activeHint")}</p>
        </article>
        <Link href="/approvals" className="group min-h-32 rounded-2xl border border-amber-200 bg-amber-50/60 p-4 shadow-[0_1px_3px_rgba(17,17,17,0.04)] transition hover:border-amber-400 hover:bg-amber-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-950 sm:min-h-36 sm:p-5">
          <div className="flex items-start justify-between gap-2">
            <h3 className="text-sm font-semibold leading-snug text-amber-950">{t("overview.snapshot.pending")}</h3>
            <span aria-hidden="true" className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-white text-amber-800"><Icon name="check" /></span>
          </div>
          <div className="mt-2 flex items-end justify-between gap-2">
            <p className="text-3xl font-semibold tabular-nums tracking-tight text-slate-950">{pending}</p>
            <Icon name="arrow" className="mb-1 h-4 w-4 text-amber-900 transition-transform group-hover:translate-x-0.5 rtl:group-hover:-translate-x-0.5" />
          </div>
          <p className="mt-1 text-xs leading-relaxed text-slate-700 sm:text-sm">{t("overview.snapshot.pendingHint")}</p>
        </Link>
      </section>

      {sectorInfo?.note && <p className="alert-warning text-sm">{sectorInfo.note}</p>}

      <NextSteps automations={automations} pending={pending} />

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1.6fr)_minmax(16rem,0.8fr)]">
        <section aria-labelledby="overview-automations-title" className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="overview-automations-title" className="text-lg font-semibold text-slate-950">{t("overview.automations.title")}</h2>
            {automations.length > 0 && <Link href="/automations" className="link inline-flex min-h-11 items-center gap-1 text-sm">{t("overview.automations.all")}<Icon name="arrow" /></Link>}
          </div>
          {automations.length === 0 ? (
            <EmptyState title={t("overview.automations.empty")}>
              <p>{t("overview.automations.empty.text")}</p>
              <Link href="/automations/new" className="btn-secondary mt-4 inline-flex items-center gap-2">{t("overview.automations.create")}<Icon name="arrow" /></Link>
            </EmptyState>
          ) : (
            <ul className="space-y-3">
              {visibleAutomations.map((item) => (
                <li key={item.id}>
                  <Link href={`/automations/${item.id}`} className="card group flex min-h-16 flex-col gap-3 transition hover:border-slate-400 hover:shadow-md sm:flex-row sm:items-center sm:justify-between">
                    <span className="min-w-0 space-y-1">
                      <span className="block truncate font-semibold text-slate-950 group-hover:text-blue-800" dir="auto">{item.name}</span>
                      <span className="block text-sm text-slate-600">{item.template.title}{item.updated_at && <> · {t("dashboard.item.updated", { date: formatDate(item.updated_at) })}</>}</span>
                    </span>
                    <span className="flex shrink-0 flex-wrap items-center gap-2">
                      {item.pending_actions > 0 && <span className="badge badge-review">{t("dashboard.item.pending", { count: item.pending_actions })}</span>}
                      <StatusBadge status={item.status} />
                      <Icon name="arrow" className="h-4 w-4 text-slate-400" />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <aside className="min-w-0 space-y-4">
          <section aria-labelledby="quick-links-title" className="card space-y-3">
            <h2 id="quick-links-title" className="font-semibold text-slate-950">{t("overview.quick.title")}</h2>
            <nav aria-label={t("overview.quick.title")} className="grid gap-2">
              <Link href="/automations/new" className="btn-secondary inline-flex min-h-11 items-center justify-start gap-2"><Icon name="workflow" />{t("overview.quick.automation")}</Link>
              <Link href="/dossiers/new" className="btn-secondary inline-flex min-h-11 items-center justify-start gap-2"><Icon name="folder" />{t("overview.quick.dossier")}</Link>
              <Link href="/documents" className="btn-secondary inline-flex min-h-11 items-center justify-start gap-2"><Icon name="document" />{t("overview.quick.documents")}</Link>
            </nav>
          </section>

          <details className="rounded-2xl border border-[#e7e7df] bg-white px-4 py-3 shadow-[0_1px_3px_rgba(17,17,17,0.03)]">
            <summary className="min-h-11 cursor-pointer list-none font-semibold text-slate-950 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-950 [&::-webkit-details-marker]:hidden">{t("overview.guardrails.summary")}</summary>
            <div className="space-y-3 pb-2">
              <p className="text-sm leading-relaxed text-slate-600">{t("overview.guardrails.intro")}</p>
              <ul className="space-y-2 text-sm leading-relaxed text-slate-700">
                {[1, 2, 3, 4].map((number) => <li key={number} className="flex items-start gap-2"><Icon name="check" className="mt-0.5 h-4 w-4 text-emerald-700" />{t(`dashboard.guardrails.${number}`)}</li>)}
              </ul>
            </div>
          </details>
        </aside>
      </div>
    </div>
  );
}
