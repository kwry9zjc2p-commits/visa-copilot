"use client";

import { useRef, useState } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { useToast } from "../context/ToastContext";
import { useLocale } from "../context/LocaleContext";

type AnalysisField = {
  field: string;
  value: string | null;
  needs_review: boolean;
};

type AnalysisResult = {
  fields: AnalysisField[];
  unread_fields: string[];
  disclaimer: string;
};

function responseDetail(response: Response, payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return `${fallback} (HTTP ${response.status}).`;
}

export function FileUpload({ onUploaded }: { onUploaded?: (docId: string) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState("");
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const xhrRef = useRef<XMLHttpRequest | null>(null);
  const { showToast } = useToast();
  const { t } = useLocale();
  const accept = ".pdf,.jpg,.jpeg,.png";
  const maxSize = 10 * 1024 * 1024;

  function validate(candidate: File) {
    const extension = `.${candidate.name.split(".").pop()?.toLowerCase()}`;
    if (!accept.split(",").includes(extension)) {
      setError(t("upload.error.format"));
      setFile(null);
      return false;
    }
    if (candidate.size === 0) {
      setError(t("upload.empty"));
      setFile(null);
      return false;
    }
    if (candidate.size > maxSize) {
      setError(t("upload.error.size"));
      setFile(null);
      return false;
    }
    setError("");
    return true;
  }

  function handleDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragOver(false);
    const candidate = event.dataTransfer.files?.[0];
    if (candidate && validate(candidate)) setFile(candidate);
  }

  function handleUpload() {
    if (!file || uploading || analyzing) return;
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

    xhr.onload = async () => {
      setUploading(false);
      if (xhr.status < 200 || xhr.status >= 300) {
        try {
          const payload = JSON.parse(xhr.responseText);
          setError(typeof payload.detail === "string" ? payload.detail : t("upload.fail"));
        } catch {
          setError(t("upload.error.import"));
        }
        xhrRef.current = null;
        return;
      }

      try {
        const document = JSON.parse(xhr.responseText) as { id?: string };
        if (!document.id) throw new Error(t("upload.error.import"));
        onUploaded?.(document.id);
        setFile(null);
        showToast(t("upload.success"), "success");
        setAnalyzing(true);

        const response = await authedFetch(`${API_URL}/api/documents/analyze/${document.id}`, { method: "POST" });
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(responseDetail(response, payload, t("upload.fail")));
        setAnalysis(payload as AnalysisResult);
      } catch (caught) {
        const message = caught instanceof Error ? caught.message : t("upload.fail");
        setError(`${t("upload.error.analysis")} ${message}`);
      } finally {
        setAnalyzing(false);
        xhrRef.current = null;
      }
    };

    xhr.onerror = () => {
      setUploading(false);
      setError(t("upload.error.network"));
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
    setFile(null);
  }

  return (
    <section className="card space-y-4" aria-labelledby="upload-title">
      <h2 id="upload-title" className="text-xl font-bold">{t("upload.title")}</h2>
      <div className="alert-warning text-sm leading-relaxed" role="note">
        {t("upload.storage.warning")}
      </div>
      <div
        onDragOver={(event) => { event.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`rounded-xl border-2 border-dashed p-6 text-center transition-colors ${dragOver ? "border-primary bg-primary-light" : "border-slate-300 bg-slate-50"}`}
      >
        <p>{t("upload.drop")}</p>
        <input
          id="document-file"
          type="file"
          accept={accept}
          aria-describedby="file-help"
          aria-label={t("upload.choose")}
          onChange={(event) => {
            const candidate = event.target.files?.[0];
            if (candidate && validate(candidate)) setFile(candidate);
          }}
          className="peer sr-only"
        />
        <label htmlFor="document-file" className="btn-secondary mt-3 cursor-pointer peer-focus-visible:ring-2 peer-focus-visible:ring-blue-500">{t("upload.choose")}</label>
        <p id="file-help" className="mt-3 text-xs text-slate-500">{t("upload.formats")}</p>
      </div>

      {file && (
        <div className="space-y-2">
          <p className="text-sm">{file.name} ({(file.size / 1024 / 1024).toFixed(2)} Mo)</p>
          {uploading && (
            <div aria-live="polite">
              <div
                role="progressbar"
                aria-label={t("upload.progress")}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress}
                className="h-2 w-full rounded bg-gray-200"
              >
                <div className="h-2 rounded bg-primary" style={{ width: `${progress}%` }} />
              </div>
              <button type="button" onClick={handleCancel} className="btn-secondary mt-2">{t("upload.cancel")}</button>
            </div>
          )}
          {!uploading && <button type="button" onClick={handleUpload} disabled={analyzing} className="btn-primary">{t("upload.import")}</button>}
        </div>
      )}

      {analyzing && <p role="status" aria-live="polite" className="text-sm text-slate-600">{t("upload.analyzing")}</p>}
      {analysis && (
        <div className="space-y-2" aria-live="polite">
          <h3 className="font-semibold">{t("upload.results")}</h3>
          {analysis.fields.map((field, index) => (
            <div key={`${field.field}-${index}`} className="rounded-xl border border-slate-200 p-3 text-sm">
              <span className="font-medium">{field.field} :</span> {field.value ?? t("upload.notRead")}
              {field.needs_review && <span className="ms-2 text-xs font-medium text-warning">{t("upload.review")}</span>}
            </div>
          ))}
          {analysis.unread_fields.length > 0 && <p className="text-sm text-warning">{t("upload.unread")} {analysis.unread_fields.join(", ")}</p>}
          <p className="text-xs text-gray-500">{analysis.disclaimer}</p>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </section>
  );
}
