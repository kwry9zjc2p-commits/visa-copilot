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

  return (
    <div className="space-y-7">
      <PageHeader
        title={t("overview.title")}
        intro={t("overview.subtitle")}
        actions={<Link href="/automations/new" className="btn-primary inline-flex items-center gap-2"><Icon name="plus" />{t("overview.newAutomation")}</Link>}
      />

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-700">
        <span>{t("sectorPicker.current", { sector: t(`sector.${sector}`) })}</span>
        {sectorInfo && sectorInfo.status !== "available" && <span className="badge bg-slate-100 text-slate-800">{t(`sector.status.${sectorInfo.status}`)}</span>}
        <button type="button" className="link min-h-11" onClick={() => setChangingSector(true)}>{t("sectorPicker.change")}</button>
      </div>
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
