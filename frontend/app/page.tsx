"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Loader } from "../components/Loader";
import { SectorPicker } from "../components/SectorPicker";
import { EmptyState, ErrorState, Icon, PageHeader, StatusBadge } from "../components/ui";
import { useLocale } from "../context/LocaleContext";
import { useToast } from "../context/ToastContext";
import { api, post, type AutomationSummary, type Catalog, type Profile, type Sector } from "../lib/automations";
import { errorKeyForResult } from "../lib/errors";

type State =
  | { phase: "loading" }
  | { phase: "error"; message: string }
  | { phase: "ready"; profile: Profile; catalog: Catalog; automations: AutomationSummary[]; pending: number };

export default function DashboardPage() {
  const { t, locale, formatDate } = useLocale();
  const { showToast } = useToast();
  const [state, setState] = useState<State>({ phase: "loading" });
  const [changingSector, setChangingSector] = useState(false);
  const [confirmKill, setConfirmKill] = useState(false);
  const [killing, setKilling] = useState(false);

  const load = useCallback(async () => {
    setState({ phase: "loading" });
    const [profile, catalog, automations, actions] = await Promise.all([
      api<Profile>("/api/profile"),
      api<Catalog>("/api/catalog", {}, locale),
      api<AutomationSummary[]>("/api/automations", {}, locale),
      api<unknown[]>("/api/actions?status=pending"),
    ]);
    if (!profile.ok || !catalog.ok || !automations.ok || !actions.ok) {
      const failed = [profile, catalog, automations, actions].find((r) => !r.ok);
      setState({ phase: "error", message: failed && !failed.ok && failed.status !== 0 && failed.status < 500 ? t(errorKeyForResult(failed)) : t("dashboard.error") });
      return;
    }
    setState({ phase: "ready", profile: profile.data, catalog: catalog.data, automations: automations.data, pending: actions.data.length });
  }, [locale, t]);

  useEffect(() => {
    load();
  }, [load]);

  async function pauseAll() {
    setKilling(true);
    const result = await api<{ paused: number }>("/api/automations/pause-all", post());
    setKilling(false);
    setConfirmKill(false);
    if (!result.ok) {
      showToast(t(errorKeyForResult(result)), "error");
      return;
    }
    showToast(t("dashboard.kill.done", { count: result.data.paused }), "success");
    load();
  }

  if (state.phase === "loading") return <Loader />;
  if (state.phase === "error") return <ErrorState message={state.message} onRetry={load} />;

  const { profile, catalog, automations, pending } = state;
  const sector = profile.business_sector;

  if (!sector || changingSector) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <PageHeader title={t("dashboard.title")} intro={t("dashboard.subtitle")} />
        <SectorPicker
          current={sector}
          onSaved={(_value: Sector) => { setChangingSector(false); load(); }}
          onCancel={sector ? () => setChangingSector(false) : undefined}
        />
      </div>
    );
  }

  const sectorInfo = catalog.sectors.find((s) => s.id === sector);
  const templates = sectorInfo?.templates ?? [];
  const activeCount = automations.filter((a) => a.status === "active").length;

  return (
    <div className="space-y-8">
      <PageHeader
        title={t("dashboard.title")}
        intro={t("dashboard.subtitle")}
        actions={templates.length > 0 ? (
          <Link href="/automations/new" className="btn-primary inline-flex items-center gap-2"><Icon name="plus" />{t("dashboard.new")}</Link>
        ) : undefined}
      />

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-700">
        <span>{t("sectorPicker.current", { sector: t(`sector.${sector}`) })}</span>
        {sectorInfo && sectorInfo.status !== "available" && <span className="badge bg-slate-100 text-slate-800">{t(`sector.status.${sectorInfo.status}`)}</span>}
        <button type="button" className="link min-h-11" onClick={() => setChangingSector(true)}>{t("sectorPicker.change")}</button>
      </div>
      {sectorInfo?.note && <p className="alert-warning text-sm">{sectorInfo.note}</p>}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <section aria-labelledby="automations-title" className="min-w-0 space-y-4">
          <h2 id="automations-title" className="sr-only">{t("dashboard.title")}</h2>
          {automations.length === 0 ? (
            <EmptyState title={t("dashboard.empty.title")}>
              {templates.length ? t("dashboard.empty.text") : t("dashboard.templates.none")}
            </EmptyState>
          ) : (
            <ul className="space-y-3">
              {automations.map((item) => (
                <li key={item.id}>
                  <Link href={`/automations/${item.id}`} className="card group flex flex-col gap-3 transition hover:border-blue-300 hover:shadow-md sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0 space-y-1">
                      <p className="truncate font-semibold text-slate-950 group-hover:text-blue-800">{item.name}</p>
                      <p className="text-sm text-slate-600">
                        {item.template.title}
                        {item.trigger && <> · {t(`mode.${item.trigger.mode}`)}</>}
                        {item.updated_at && <> · {t("dashboard.item.updated", { date: formatDate(item.updated_at) })}</>}
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      {item.pending_actions > 0 && <span className="badge badge-review">{t("dashboard.item.pending", { count: item.pending_actions })}</span>}
                      <StatusBadge status={item.status} />
                      <Icon name="arrow" className="h-4 w-4 text-slate-400" />
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}

          {templates.length > 0 && (
            <section aria-labelledby="templates-title" className="space-y-3 pt-2">
              <h2 id="templates-title" className="text-lg font-semibold text-slate-950">{t("dashboard.templates.title")}</h2>
              <ul className="grid gap-3 md:grid-cols-2">
                {templates.map((template) => (
                  <li key={template.id} className="card flex flex-col gap-3">
                    <div className="flex-1 space-y-1.5">
                      <h3 className="font-semibold text-slate-950">{template.title}</h3>
                      <p className="text-sm leading-relaxed text-slate-600">{template.description}</p>
                    </div>
                    <Link href={`/automations/new?template=${template.id}`} className="btn-secondary inline-flex items-center justify-center gap-2 py-2 text-sm" aria-label={`${t("dashboard.templates.start")} : ${template.title}`}>
                      {t("dashboard.templates.start")}<Icon name="arrow" />
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </section>

        <aside className="min-w-0 space-y-4">
          <section aria-labelledby="pending-title" className="card space-y-2">
            <h2 id="pending-title" className="font-semibold text-slate-950">{t("dashboard.pending.title")}</h2>
            <p className="text-sm text-slate-700">{pending ? t("dashboard.pending.count", { count: pending }) : t("dashboard.pending.none")}</p>
            {pending > 0 && <Link href="/approvals" className="link inline-flex min-h-11 items-center gap-1 text-sm">{t("dashboard.pending.link")}<Icon name="arrow" /></Link>}
          </section>

          <section aria-labelledby="kill-title" className="card space-y-3">
            <h2 id="kill-title" className="flex items-center gap-2 font-semibold text-slate-950"><Icon name="pause" />{t("dashboard.kill.title")}</h2>
            <p className="text-sm text-slate-700">{t("dashboard.kill.text")}</p>
            {activeCount === 0 ? (
              <p className="text-sm text-slate-500">{t("dashboard.kill.noneActive")}</p>
            ) : confirmKill ? (
              <div role="alertdialog" aria-labelledby="kill-confirm" className="space-y-3 rounded-xl bg-red-50 p-3">
                <p id="kill-confirm" className="text-sm font-medium text-red-950">{t("dashboard.kill.confirm")}</p>
                <div className="flex flex-wrap gap-2">
                  <button type="button" onClick={pauseAll} disabled={killing} aria-busy={killing} className="btn-danger py-2 text-sm">{t("dashboard.kill.yes")}</button>
                  <button type="button" onClick={() => setConfirmKill(false)} className="btn-secondary py-2 text-sm">{t("common.cancel")}</button>
                </div>
              </div>
            ) : (
              <button type="button" onClick={() => setConfirmKill(true)} className="btn-ghost-danger w-full">{t("dashboard.kill.button")}</button>
            )}
          </section>

          <section aria-labelledby="guard-title" className="rounded-2xl bg-slate-900 p-5 text-slate-100">
            <h2 id="guard-title" className="mb-3 flex items-center gap-2 font-semibold text-white"><Icon name="shield" />{t("dashboard.guardrails.title")}</h2>
            <ul className="space-y-2 text-sm leading-relaxed">
              {[1, 2, 3, 4].map((n) => (
                <li key={n} className="flex items-start gap-2"><Icon name="check" className="mt-0.5 h-4 w-4 text-emerald-300" />{t(`dashboard.guardrails.${n}`)}</li>
              ))}
            </ul>
          </section>
        </aside>
      </div>
    </div>
  );
}
