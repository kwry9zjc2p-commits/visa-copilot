"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader } from "../../components/Loader";
import { EmptyState, ErrorState, PageHeader, StatusBadge } from "../../components/ui";
import { useLocale } from "../../context/LocaleContext";
import { useToast } from "../../context/ToastContext";
import { api, post, type AutomationStatus, type Sector } from "../../lib/automations";

type AdminUser = { id: number; email: string; is_admin: boolean; business_sector: Sector | null };
type AdminAutomation = { id: number; user_id: number; template_id: string; status: AutomationStatus; created_at: string };
type Page<T> = { items: T[]; total: number };

export default function AdminPage() {
  const { t } = useLocale();
  const { showToast } = useToast();
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [automations, setAutomations] = useState<AdminAutomation[]>([]);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setError("");
    setUsers(null);
    const [u, a] = await Promise.all([
      api<Page<AdminUser>>("/api/admin/users?size=100"),
      api<Page<AdminAutomation>>("/api/admin/automations?size=100"),
    ]);
    if (!u.ok || !a.ok) { setError(t("admin.error")); return; }
    setUsers(u.data.items);
    setAutomations(a.data.items);
  }, [t]);

  useEffect(() => { load(); }, [load]);

  async function toggleAdmin(id: number) {
    setBusyId(id);
    const result = await api(`/api/admin/users/${id}/toggle_admin`, post());
    setBusyId(null);
    if (!result.ok) { showToast(t("admin.toggleError"), "error"); return; }
    showToast(t("admin.toggled"), "success");
    load();
  }

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!users) return <Loader />;

  return (
    <div className="space-y-6">
      <PageHeader title={t("admin.title")} intro={t("admin.intro")} />
      <section aria-labelledby="admin-users" className="card space-y-3">
        <h2 id="admin-users" className="text-lg font-semibold text-slate-950">{t("admin.users")}</h2>
        {users.length === 0 ? <EmptyState title={t("admin.empty")} /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[32rem] text-sm">
              <thead><tr className="border-b border-slate-200 text-start text-slate-700">
                <th scope="col" className="p-2 text-start">{t("admin.email")}</th>
                <th scope="col" className="p-2 text-start">{t("admin.sector")}</th>
                <th scope="col" className="p-2 text-start">{t("admin.role")}</th>
                <th scope="col" className="p-2"><span className="sr-only">{t("admin.role")}</span></th>
              </tr></thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id} className="border-b border-slate-100">
                    <td className="break-all p-2" dir="ltr">{u.email}</td>
                    <td className="p-2">{u.business_sector ? t(`sector.${u.business_sector}`) : t("admin.none")}</td>
                    <td className="p-2">{u.is_admin ? t("admin.role.admin") : t("admin.role.user")}</td>
                    <td className="p-2 text-end">
                      <button type="button" onClick={() => toggleAdmin(u.id)} disabled={busyId === u.id} aria-busy={busyId === u.id} className="btn-secondary py-1.5 text-sm">
                        {u.is_admin ? t("admin.demote") : t("admin.promote")}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section aria-labelledby="admin-automations" className="card space-y-3">
        <h2 id="admin-automations" className="text-lg font-semibold text-slate-950">{t("admin.automations")}</h2>
        {automations.length === 0 ? <EmptyState title={t("admin.empty")} /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[28rem] text-sm">
              <thead><tr className="border-b border-slate-200 text-slate-700">
                <th scope="col" className="p-2 text-start">{t("admin.template")}</th>
                <th scope="col" className="p-2 text-start">{t("admin.owner")}</th>
                <th scope="col" className="p-2 text-start">{t("admin.status")}</th>
              </tr></thead>
              <tbody>
                {automations.map((a) => (
                  <tr key={a.id} className="border-b border-slate-100">
                    <td className="p-2 font-mono text-xs">{a.template_id}</td>
                    <td className="p-2">{a.user_id}</td>
                    <td className="p-2"><StatusBadge status={a.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
