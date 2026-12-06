"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { DossierStatusBadge } from "../../components/DossierBits";
import { Loader } from "../../components/Loader";
import { EmptyState, ErrorState, Icon, PageHeader } from "../../components/ui";
import { useLocale } from "../../context/LocaleContext";
import { api } from "../../lib/automations";
import { DOSSIER_KINDS, DOSSIER_STATUSES, filterQuery, type DossierPage, type ListFilters } from "../../lib/dossiers";
import { errorKeyForResult } from "../../lib/errors";

const PAGE_SIZE = 20;

export default function DossiersPage() {
  const { t, locale, formatDateTime } = useLocale();
  const [filters, setFilters] = useState<ListFilters>({ archived: "false", page: 1 });
  const [search, setSearch] = useState("");
  const [data, setData] = useState<DossierPage | null>(null);
  const [error, setError] = useState("");

  const requestId = useRef(0);
  const load = useCallback(async () => {
    setError("");
    setData(null);
    const current = ++requestId.current;
    const result = await api<DossierPage>(`/api/dossiers${filterQuery({ ...filters, page_size: PAGE_SIZE })}`, {}, locale);
    if (current !== requestId.current) return;
    if (!result.ok) {
      // A failed load is shown as an error, never as an empty list.
      setError(result.status === 0 || result.status >= 500 ? t("dossiers.error") : t(errorKeyForResult(result)));
      return;
    }
    setData(result.data);
  }, [filters, locale, t]);

  useEffect(() => {
    // Deep link from the dashboard (?review=1), read once so the page stays static.
    if (new URLSearchParams(window.location.search).get("review") === "1") setFilters((f) => ({ ...f, review: true, page: 1 }));
  }, []);

  useEffect(() => { void load(); }, [load]);

  function update(next: Partial<ListFilters>) {
    setFilters((current) => ({ ...current, ...next, page: next.page ?? 1 }));
  }

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    update({ q: search });
  }

  const filtered = Boolean(filters.q || filters.status || filters.kind || filters.review || filters.archived !== "false");
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title={t("dossiers.title")}
        intro={t("dossiers.intro")}
        actions={<>
          <Link href="/dossiers/new" className="btn-primary"><Icon name="plus" />{t("dossiers.new")}</Link>
          <Link href="/dossiers/export" className="btn-secondary">{t("dossiers.export")}</Link>
        </>}
      />

      <section aria-labelledby="order-steps-title" className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
        <h2 id="order-steps-title" className="text-base font-semibold text-slate-950">{t("orders.steps.title")}</h2>
        <ol className="mt-3 grid gap-3 text-sm text-slate-700 sm:grid-cols-3">
          {([1, 2, 3] as const).map((n) => (
            <li key={n} className="flex gap-3">
              <span aria-hidden="true" className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-blue-50 font-semibold text-blue-800">{n}</span>
              <span>{t(`orders.steps.${n}`)}</span>
            </li>
          ))}
        </ol>
      </section>

      <section className="card space-y-4" aria-label={t("dossiers.search")}>
        <form role="search" onSubmit={submitSearch} className="flex flex-col gap-2 sm:flex-row">
          <label htmlFor="dossier-search" className="sr-only">{t("dossiers.search")}</label>
          <input id="dossier-search" type="search" className="input" dir="auto" maxLength={100} value={search} placeholder={t("dossiers.search.placeholder")} onChange={(e) => setSearch(e.target.value)} />
          <button type="submit" className="btn-secondary">{t("dossiers.search.submit")}</button>
        </form>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label htmlFor="filter-status" className="field-label">{t("dossiers.filter.status")}</label>
            <select id="filter-status" className="input" value={filters.status ?? ""} onChange={(e) => update({ status: e.target.value || undefined })}>
              <option value="">{t("dossiers.filter.any")}</option>
              {DOSSIER_STATUSES.map((s) => <option key={s} value={s}>{t(`dossiers.status.${s}`)}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="filter-kind" className="field-label">{t("dossiers.filter.kind")}</label>
            <select id="filter-kind" className="input" value={filters.kind ?? ""} onChange={(e) => update({ kind: e.target.value || undefined })}>
              <option value="">{t("dossiers.filter.any")}</option>
              {DOSSIER_KINDS.map((k) => <option key={k} value={k}>{t(`dossiers.kind.${k}`)}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="filter-archived" className="field-label">{t("dossiers.filter.archived")}</label>
            <select id="filter-archived" className="input" value={filters.archived ?? "false"} onChange={(e) => update({ archived: e.target.value as ListFilters["archived"] })}>
              {(["false", "true", "all"] as const).map((a) => <option key={a} value={a}>{t(`dossiers.filter.archived.${a}`)}</option>)}
            </select>
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label className="inline-flex min-h-11 items-center gap-2 text-sm text-slate-800">
            <input type="checkbox" className="h-4 w-4" checked={Boolean(filters.review)} onChange={(e) => update({ review: e.target.checked })} />
            {t("dossiers.filter.review")}
          </label>
          {filtered && (
            <button type="button" className="link text-sm" onClick={() => { setSearch(""); setFilters({ archived: "false", page: 1 }); }}>{t("dossiers.filter.reset")}</button>
          )}
        </div>
      </section>

      {error ? <ErrorState message={error} onRetry={load} /> : data === null ? <Loader label={t("dossiers.loading")} /> : data.items.length === 0 ? (
        filtered ? <EmptyState title={t("dossiers.empty.filtered")} /> : (
          <EmptyState title={t("dossiers.empty")}>
            <p>{t("dossiers.empty.text")}</p>
            <Link href="/dossiers/new" className="btn-primary mt-4"><Icon name="plus" />{t("dossiers.new")}</Link>
          </EmptyState>
        )
      ) : (
        <section aria-live="polite" className="space-y-3">
          <p className="text-sm text-slate-600">{t("dossiers.count", { count: data.total })}</p>
          <ul className="space-y-3">
            {data.items.map((dossier) => (
              <li key={dossier.id} className="card p-4 sm:p-5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 space-y-1">
                    <Link href={`/dossiers/${dossier.id}`} className="link inline-flex min-h-11 items-center break-words text-base font-semibold" dir="auto">
                      {dossier.fields.reference || `${t("dossiers.noReference")} (#${dossier.id})`}
                    </Link>
                    <p className="text-sm text-slate-700" dir="auto">
                      {t(`dossiers.kind.${dossier.kind}`)}
                      {dossier.fields.client_name && <> · {dossier.fields.client_name}</>}
                      {dossier.fields.destination && <> · {dossier.fields.destination}</>}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {dossier.archived_at && <span className="badge bg-slate-200 text-slate-800">{t("dossiers.archived")}</span>}
                    <DossierStatusBadge status={dossier.status} />
                  </div>
                </div>
                <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-600">
                  {dossier.fields_to_review.length > 0 && <span className="font-medium text-amber-900">{t("dossiers.item.review", { count: dossier.fields_to_review.length })}</span>}
                  {dossier.checklist_open > 0 && <span>{t("dossiers.item.missing", { count: dossier.checklist_open })}</span>}
                  <span>{t("dossiers.item.docs", { count: dossier.documents.length })}</span>
                  {dossier.follow_ups && dossier.follow_ups.pending + dossier.follow_ups.to_send > 0 && <span>{t("orders.list.followUpsOpen", { count: dossier.follow_ups.pending + dossier.follow_ups.to_send })}</span>}
                  {dossier.follow_ups?.last_done_at && <span>{t("orders.list.lastFollowUp", { date: formatDateTime(dossier.follow_ups.last_done_at) })}</span>}
                  {dossier.updated_at && <span>{t("dossiers.item.updated", { date: formatDateTime(dossier.updated_at) })}</span>}
                </p>
              </li>
            ))}
          </ul>
          {pages > 1 && (
            <nav aria-label={t("dossiers.page", { page: data.page, pages })} className="flex items-center justify-between gap-2">
              <button type="button" className="btn-secondary" disabled={data.page <= 1} onClick={() => update({ page: data.page - 1 })}>{t("dossiers.page.prev")}</button>
              <span className="text-sm text-slate-700">{t("dossiers.page", { page: data.page, pages })}</span>
              <button type="button" className="btn-secondary" disabled={data.page >= pages} onClick={() => update({ page: data.page + 1 })}>{t("dossiers.page.next")}</button>
            </nav>
          )}
        </section>
      )}
    </div>
  );
}
