"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { errorKeyForStatus } from "../lib/errors";
import { useLocale } from "../context/LocaleContext";
import { useToast } from "../context/ToastContext";
import { Loader } from "./Loader";
import { AnalysisBadge } from "./DossierBits";

type StoredDocument = { id: string; filename: string; mime_type: string; size: number; uploaded_at?: string | null; analysis_status?: string | null; dossier_ids?: number[] };

const typeLabel: Record<string, string> = { "application/pdf": "PDF", "image/jpeg": "JPG", "image/png": "PNG" };

/**
 * Lists the current user's uploaded documents and lets them delete each one.
 * Nothing is cached in web storage: the list is always fetched from the API.
 */
export function DocumentLibrary({ refreshKey = 0 }: { refreshKey?: number }) {
  const { t, formatFileSize, formatDateTime } = useLocale();
  const { showToast } = useToast();
  const [documents, setDocuments] = useState<StoredDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState("");
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<"all" | "pdf" | "image">("all");
  const visibleDocuments = documents.filter((doc) => doc.filename.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()) && (typeFilter === "all" || (typeFilter === "pdf" ? doc.mime_type === "application/pdf" : doc.mime_type.startsWith("image/"))));
  const headingRef = useRef<HTMLHeadingElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const triggerRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(false);
    try {
      const response = await authedFetch(`${API_URL}/api/documents/`);
      if (!response.ok) throw new Error("load_failed");
      const payload = await response.json();
      setDocuments(Array.isArray(payload) ? payload : []);
    } catch {
      setLoadError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load, refreshKey]);

  useEffect(() => {
    if (confirmingId) confirmRef.current?.focus();
  }, [confirmingId]);

  function askDelete(id: string) {
    setDeleteError("");
    setConfirmingId(id);
  }

  function cancelDelete() {
    const id = confirmingId;
    setConfirmingId(null);
    if (id) window.setTimeout(() => triggerRefs.current[id]?.focus(), 0);
  }

  async function confirmDelete(doc: StoredDocument) {
    if (deletingId) return;
    setDeletingId(doc.id);
    setDeleteError("");
    try {
      const response = await authedFetch(`${API_URL}/api/documents/${encodeURIComponent(doc.id)}`, { method: "DELETE" });
      // 404 means it is already gone: treat as deleted so the list stays truthful.
      if (!response.ok && response.status !== 404) {
        setDeleteError(response.status >= 500 || response.status === 0 ? t("library.deleteError") : t(errorKeyForStatus(response.status)));
        return;
      }
      setDocuments((current) => current.filter((item) => item.id !== doc.id));
      setConfirmingId(null);
      showToast(t("library.deleted"), "success");
      headingRef.current?.focus();
    } catch {
      setDeleteError(t("library.deleteError"));
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <section className="card space-y-4" aria-labelledby="library-title" aria-busy={loading}>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <h3 id="library-title" ref={headingRef} tabIndex={-1} className="text-lg font-bold tracking-tight text-slate-900 focus:outline-none">{t("library.title")}</h3>
            {!loading && !loadError && <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">{documents.length}</span>}
          </div>
          <p className="mt-1 text-sm text-slate-600">{t("library.subtitle")}</p>
        </div>
        {!loading && !loadError && documents.length > 0 && (
          <div className="grid grid-cols-2 gap-2 sm:flex sm:items-center">
            <label className="sr-only" htmlFor="document-search">{t("library.search")}</label>
            <input id="document-search" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder={t("library.search")} className="input min-w-0 sm:w-56" />
            <label className="sr-only" htmlFor="document-type">{t("library.filter")}</label>
            <select id="document-type" value={typeFilter} onChange={(event) => setTypeFilter(event.target.value as "all" | "pdf" | "image")} className="input min-w-0 sm:w-36">
              <option value="all">{t("library.filter.all")}</option>
              <option value="pdf">{t("library.filter.pdf")}</option>
              <option value="image">{t("library.filter.image")}</option>
            </select>
          </div>
        )}
      </div>

      {loading && <Loader label={t("library.loading")} />}

      {!loading && loadError && (
        <div role="alert" className="alert-error flex flex-col gap-3 text-sm sm:flex-row sm:items-center sm:justify-between">
          <span>{t("library.error")}</span>
          <button type="button" onClick={() => void load()} className="btn-secondary min-h-10 py-2 text-sm">{t("common.retry")}</button>
        </div>
      )}

      {!loading && !loadError && documents.length === 0 && (
        <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700">{t("library.empty")}</p>
      )}

      {!loading && !loadError && documents.length > 0 && <p className="text-sm text-slate-600">{t("library.note")}</p>}

      {!loading && !loadError && documents.length > 0 && visibleDocuments.length === 0 && (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 px-5 py-8 text-center">
          <p className="font-semibold text-slate-800">{t("library.noResults")}</p>
          <button type="button" onClick={() => { setSearch(""); setTypeFilter("all"); }} className="mt-2 text-sm font-semibold text-emerald-800 underline underline-offset-4">{t("library.reset")}</button>
        </div>
      )}

      {!loading && !loadError && visibleDocuments.length > 0 && (
        <ul className="grid gap-3 sm:grid-cols-2">
          {visibleDocuments.map((doc) => {
            const confirming = confirmingId === doc.id;
            const deleting = deletingId === doc.id;
            return (
              <li key={doc.id} className="rounded-2xl border border-slate-200 bg-white p-4 transition hover:border-slate-300 hover:shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex min-w-0 items-center gap-3">
                    <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-xl text-xs font-bold ${doc.mime_type === "application/pdf" ? "bg-rose-50 text-rose-700" : "bg-emerald-50 text-emerald-800"}`} aria-hidden="true">
                      {typeLabel[doc.mime_type] ?? "DOC"}
                    </span>
                    <div className="min-w-0">
                      <p className="line-clamp-2 break-all font-semibold text-slate-900" dir="auto">{doc.filename}</p>
                      <p className="text-sm text-slate-600">{typeLabel[doc.mime_type] ?? doc.mime_type} · {formatFileSize(doc.size)}</p>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                        {doc.uploaded_at && <span>{t("documents.uploaded", { date: formatDateTime(doc.uploaded_at) })}</span>}
                        {doc.analysis_status && <AnalysisBadge status={doc.analysis_status} />}
                        {doc.dossier_ids && doc.dossier_ids.length > 0 && <span>{t("documents.linked", { count: doc.dossier_ids.length })}</span>}
                      </div>
                    </div>
                  </div>
                  {!confirming && (
                    <button
                      ref={(node) => { triggerRefs.current[doc.id] = node; }}
                      type="button"
                      onClick={() => askDelete(doc.id)}
                      aria-label={t("library.delete.aria", { name: doc.filename })}
                      className="btn-ghost-danger"
                    >
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-4 w-4" aria-hidden="true">
                        <path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                      {t("library.delete")}
                    </button>
                  )}
                </div>

                {confirming && (
                  <div role="group" aria-labelledby={`confirm-${doc.id}`} className="mt-3 space-y-3 rounded-xl border border-red-200 bg-red-50 p-4">
                    <p id={`confirm-${doc.id}`} className="text-sm font-medium text-red-950">{t("library.confirm.question", { name: doc.filename })}</p>
                    {deleteError && <p role="alert" className="text-sm font-medium text-red-800">{deleteError}</p>}
                    <div className="flex flex-col gap-2 sm:flex-row">
                      <button ref={confirmRef} type="button" onClick={() => void confirmDelete(doc)} disabled={deleting} aria-busy={deleting} className="btn-danger">
                        {deleting ? t("library.deleting") : t("library.confirm.yes")}
                      </button>
                      <button type="button" onClick={cancelDelete} disabled={deleting} className="btn-secondary min-h-11 py-2.5">{t("library.confirm.no")}</button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
