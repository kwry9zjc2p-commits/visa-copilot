"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader } from "../../components/Loader";
import { EmptyState, ErrorState, PageHeader } from "../../components/ui";
import { useLocale } from "../../context/LocaleContext";
import { api, type ActivityEntry } from "../../lib/automations";
import { errorKeyForResult } from "../../lib/errors";
import { messages } from "../../lib/i18n";

export default function ActivityPage() {
  const { t, formatDateTime } = useLocale();
  const [entries, setEntries] = useState<ActivityEntry[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    setEntries(null);
    const result = await api<ActivityEntry[]>("/api/activity");
    if (!result.ok) { setError(result.status === 0 || result.status >= 500 ? t("activity.error") : t(errorKeyForResult(result))); return; }
    setEntries(result.data);
  }, [t]);

  useEffect(() => { load(); }, [load]);

  const label = (action: string) => (`activity.${action}` in messages.fr ? t(`activity.${action}`) : t("activity.unknown"));

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title={t("activity.title")} intro={t("activity.intro")} />
      {error ? <ErrorState message={error} onRetry={load} /> : entries === null ? <Loader /> : entries.length === 0 ? (
        <EmptyState title={t("activity.empty")} />
      ) : (
        <ol className="card divide-y divide-slate-200 p-0">
          {entries.map((entry) => (
            <li key={entry.id} className="flex flex-col gap-0.5 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
              <span className="font-medium text-slate-900">{label(entry.action)}</span>
              <span className="text-sm text-slate-600">
                {entry.created_at ? formatDateTime(entry.created_at) : ""}
                {entry.entity_id && (
                  <span className="ms-2 text-slate-500">
                    {/^\d+$/.test(entry.entity_id) && `activity.entity.${entry.entity_type}` in messages.fr ? t("activity.ref", { type: t(`activity.entity.${entry.entity_type}`), id: entry.entity_id }) : `#${entry.entity_id}`}
                  </span>
                )}
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
