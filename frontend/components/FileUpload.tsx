"use client";

import { useEffect, useRef, useState } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { errorKeyForStatus } from "../lib/errors";
import type { MessageKey } from "../lib/i18n";
import { useToast } from "../context/ToastContext";
import { useLocale } from "../context/LocaleContext";

type AnalysisField = { field: string; value: string | null; needs_review: boolean };
type AnalysisResult = { fields: AnalysisField[]; unread_fields: string[]; disclaimer?: string };

const ACCEPT = ".pdf,.jpg,.jpeg,.png";
const MAX_SIZE = 10 * 1024 * 1024;
const KNOWN_FIELDS = new Set(["nom", "date_expiration", "devise", "montant"]);

/** Upload failures: never surface the backend `detail`, only localized guidance. */
export function uploadErrorKey(status: number): MessageKey {
  if (status === 400 || status === 415) return "upload.error.rejected";
  if (status === 413) return "upload.error.size";
  if (status === 0 || status === 401 || status === 403 || status === 429 || status >= 500) return errorKeyForStatus(status);
  return "upload.error.import";
}

export function analysisErrorKey(status: number): MessageKey {
  if (status === 503) return "upload.error.ocrUnavailable";
  if (status === 422) return "upload.error.unreadable";
  if (status === 401) return "errors.session";
  return "upload.error.analysis";
}

export function FileUpload({ onUploaded, onAnalyzed }: { onUploaded?: (docId: string) => void; onAnalyzed?: (docId: string) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState("");
  const [consent, setConsent] = useState(false);
  const [consentError, setConsentError] = useState(false);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const xhrRef = useRef<XMLHttpRequest | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const cameraRef = useRef<HTMLInputElement>(null);
  const consentRef = useRef<HTMLInputElement>(null);
  const { showToast } = useToast();
  const { t, formatFileSize } = useLocale();

  useEffect(() => {
    if (!file || !file.type.startsWith("image/")) { setPreviewUrl(null); return; }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function resetInput() {
    if (inputRef.current) inputRef.current.value = "";
    if (cameraRef.current) cameraRef.current.value = "";
  }

  function validate(candidate: File) {
    const extension = `.${candidate.name.split(".").pop()?.toLowerCase()}`;
    let message = "";
    if (!ACCEPT.split(",").includes(extension)) message = t("upload.error.format");
    else if (candidate.size === 0) message = t("upload.empty");
    else if (candidate.size > MAX_SIZE) message = t("upload.error.size");
    if (message) {
      setError(message);
      setFile(null);
      resetInput();
      return false;
    }
    setError("");
    return true;
  }

  function select(candidate: File | undefined) {
    setAnalysis(null);
    if (candidate && validate(candidate)) setFile(candidate);
  }

  function handleDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragOver(false);
    if (uploading || analyzing) return;
    select(event.dataTransfer.files?.[0]);
  }

  async function analyze(docId: string) {
    setAnalyzing(true);
    try {
      const response = await authedFetch(`${API_URL}/api/documents/analyze/${encodeURIComponent(docId)}`, { method: "POST" });
      const payload = await response.json().catch(() => null);
      if (!response.ok || !payload || !Array.isArray(payload.fields)) {
        setError(t(response.ok ? "upload.error.analysis" : analysisErrorKey(response.status)));
        return;
      }
      setAnalysis({ fields: payload.fields, unread_fields: Array.isArray(payload.unread_fields) ? payload.unread_fields : [] });
    } catch {
      setError(t("upload.error.analysis"));
    } finally {
      setAnalyzing(false);
      // The backend stores the analysis status even when analysis fails: let lists refresh it.
      onAnalyzed?.(docId);
    }
  }

  function handleUpload() {
    if (!file || uploading || analyzing) return;
    if (!consent) {
      setConsentError(true);
      consentRef.current?.focus();
      return;
    }
    setUploading(true);
    setProgress(0);
    setError("");
    setAnalysis(null);

    const formData = new FormData();
    formData.append("file", file);
    const xhr = new XMLHttpRequest();
    xhrRef.current = xhr;
    xhr.open("POST", `${API_URL}/api/documents/upload`);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) setProgress(Math.round((event.loaded / event.total) * 100));
    };

    xhr.onload = () => {
      setUploading(false);
      xhrRef.current = null;
      if (xhr.status < 200 || xhr.status >= 300) {
        setError(t(uploadErrorKey(xhr.status)));
        return;
      }
      let docId: string | undefined;
      try {
        docId = (JSON.parse(xhr.responseText) as { id?: string }).id;
      } catch { /* handled below */ }
      if (!docId) {
        setError(t("upload.error.import"));
        return;
      }
      setFile(null);
      resetInput();
      // Consent is given per document.
      setConsent(false);
      showToast(t("upload.success"), "success");
      onUploaded?.(docId);
      void analyze(docId);
    };

    xhr.onerror = () => {
      setUploading(false);
      setError(t("errors.network"));
      xhrRef.current = null;
    };
    xhr.onabort = () => {
      setUploading(false);
      setProgress(0);
      xhrRef.current = null;
    };
    xhr.send(formData);
  }

  function handleCancel() {
    xhrRef.current?.abort();
    setUploading(false);
    setProgress(0);
  }

  function handleRemove() {
    setFile(null);
    setError("");
    resetInput();
  }

  const busy = uploading || analyzing;
  const fileDescribedBy = ["file-help", error ? "upload-error" : null].filter(Boolean).join(" ");

  return (
    <section className="card space-y-5" aria-labelledby="upload-title">
      <div><h3 id="upload-title" className="text-lg font-bold tracking-tight text-slate-900">{t("upload.title")}</h3><p className="mt-1 text-sm text-slate-600">{t("upload.subtitle")}</p></div>

      <div className="alert-warning flex gap-3 text-sm leading-relaxed" role="note">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" aria-hidden="true">
          <path d="M12 9v4m0 3h.01M10.3 4.3 2.6 18a2 2 0 0 0 1.7 3h15.4a2 2 0 0 0 1.7-3L13.7 4.3a2 2 0 0 0-3.4 0Z" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <p>{t("upload.storage.warning")}</p>
      </div>

      <div
        onDragOver={(event) => { event.preventDefault(); if (!busy) setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`rounded-2xl border-2 border-dashed p-6 text-center transition-colors sm:p-8 ${dragOver ? "border-emerald-600 bg-emerald-50" : "border-slate-300 bg-slate-50 hover:border-slate-400"}`}
      >
        <p className="font-semibold text-slate-900">{t("upload.drop")}</p><p className="mt-1 text-xs text-slate-500">{t("upload.drop.hint")}</p>
        <input
          ref={cameraRef}
          id="document-camera"
          type="file"
          accept="image/*"
          capture="environment"
          disabled={busy}
          aria-describedby={fileDescribedBy}
          aria-label={t("upload.camera")}
          onChange={(event) => select(event.target.files?.[0])}
          className="sr-only"
        />
        <input
          ref={inputRef}
          id="document-file"
          type="file"
          accept={ACCEPT}
          disabled={busy}
          aria-describedby={fileDescribedBy}
          aria-invalid={Boolean(error) && !file}
          aria-label={t("upload.choose")}
          onChange={(event) => select(event.target.files?.[0])}
          className="peer sr-only"
        />
        <label htmlFor="document-file" className="btn-secondary mt-3 cursor-pointer peer-focus-visible:ring-2 peer-focus-visible:ring-blue-600 peer-focus-visible:ring-offset-2 peer-disabled:cursor-not-allowed peer-disabled:opacity-60">
          {t("upload.choose")}
        </label>
        <button type="button" disabled={busy} onClick={() => cameraRef.current?.click()} className="btn-primary mt-3 sm:ms-2">
          {t("upload.camera")}
        </button>
        <p id="file-help" className="mt-3 text-sm text-slate-600">{t("upload.formats")}</p>
      </div>

      {file && (
        <div className="space-y-4 rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4 sm:p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">\n            {previewUrl && <img src={previewUrl} alt={t("upload.preview")} className="h-32 w-full rounded-xl border border-slate-200 bg-white object-contain sm:w-28" />}\n            <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <p className="min-w-0 text-slate-800">
              <span className="text-slate-600">{t("upload.selected")}</span>{" "}
              <span className="break-all font-semibold" dir="auto">{file.name}</span>{" "}
              <span className="whitespace-nowrap text-slate-600">({formatFileSize(file.size)})</span>
            </p>
            {!uploading && <button type="button" onClick={handleRemove} className="btn-ghost-danger min-h-10">{t("upload.remove")}</button>}
            </div></div>
          </div>

          <div>
            <div className="flex items-start gap-3">
              <input
                ref={consentRef}
                id="upload-consent"
                type="checkbox"
                checked={consent}
                disabled={uploading}
                onChange={(event) => { setConsent(event.target.checked); if (event.target.checked) setConsentError(false); }}
                aria-invalid={consentError}
                aria-describedby={consentError ? "upload-consent-error" : undefined}
                className="mt-0.5 h-5 w-5 shrink-0 rounded border-slate-400 accent-blue-700"
              />
              <label htmlFor="upload-consent" className="text-sm leading-relaxed text-slate-800">{t("upload.consent")}</label>
            </div>
            {consentError && <p id="upload-consent-error" className="field-error ms-8">{t("upload.consent.required")}</p>}
          </div>

          {uploading ? (
            <div className="space-y-2">
              <div
                role="progressbar"
                aria-label={t("upload.progress")}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress}
                className="h-2 w-full overflow-hidden rounded-full bg-slate-200"
              >
                <div className="h-2 rounded-full bg-blue-700 transition-[width]" style={{ width: `${progress}%` }} />
              </div>
              <button type="button" onClick={handleCancel} className="btn-secondary">{t("upload.cancel")}</button>
            </div>
          ) : (
            <button type="button" onClick={handleUpload} disabled={analyzing} className="btn-primary w-full sm:w-auto">{t("upload.import")}</button>
          )}
        </div>
      )}

      {analyzing && <p role="status" className="text-sm text-slate-700">{t("upload.analyzing")}</p>}

      {analysis && (
        <div className="space-y-3" aria-live="polite">
          <h4 className="font-semibold text-slate-900">{t("upload.results")}</h4>
          <dl className="divide-y divide-slate-200 rounded-xl border border-slate-200 text-sm">
            {analysis.fields.map((field, index) => (
              <div key={`${field.field}-${index}`} className="flex flex-wrap items-center justify-between gap-2 p-3">
                <dt className="font-medium text-slate-700">{KNOWN_FIELDS.has(field.field) ? t(`upload.field.${field.field}`) : field.field}</dt>
                <dd className="flex items-center gap-2 text-slate-900">
                  <span dir="auto">{field.value ?? t("upload.notRead")}</span>
                  {field.needs_review && <span className="badge badge-review">{t("upload.review")}</span>}
                </dd>
              </div>
            ))}
          </dl>
          {analysis.unread_fields.length > 0 && (
            <p className="text-sm text-amber-900">
              {t("upload.unread")} {analysis.unread_fields.map((name) => (KNOWN_FIELDS.has(name) ? t(`upload.field.${name}`) : name)).join(", ")}
            </p>
          )}
          <p className="text-sm text-slate-600">{t("upload.analysis.disclaimer")}</p>
        </div>
      )}

      {error && <p id="upload-error" role="alert" className="alert-error text-sm">{error}</p>}
    </section>
  );
}
