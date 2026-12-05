"use client";

import { useRef, useState } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { useToast } from "../context/ToastContext";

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

function responseDetail(response: Response, payload: unknown): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return `La requête a échoué (HTTP ${response.status}).`;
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
  const accept = ".pdf,.jpg,.jpeg,.png";
  const maxSize = 10 * 1024 * 1024;

  function validate(candidate: File) {
    const extension = `.${candidate.name.split(".").pop()?.toLowerCase()}`;
    if (!accept.split(",").includes(extension)) {
      setError("Format non accepté. Utilisez PDF, JPG ou PNG.");
      setFile(null);
      return false;
    }
    if (candidate.size === 0) {
      setError("Le fichier est vide.");
      setFile(null);
      return false;
    }
    if (candidate.size > maxSize) {
      setError("Fichier trop volumineux (maximum 10 Mo).");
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
          setError(typeof payload.detail === "string" ? payload.detail : "Échec de l’import.");
        } catch {
          setError("Échec de l’import. Vérifiez le fichier puis réessayez.");
        }
        xhrRef.current = null;
        return;
      }

      try {
        const document = JSON.parse(xhr.responseText) as { id?: string };
        if (!document.id) throw new Error("Réponse invalide du serveur.");
        onUploaded?.(document.id);
        setFile(null);
        showToast("Document importé", "success");
        setAnalyzing(true);

        const response = await authedFetch(`${API_URL}/api/documents/analyze/${document.id}`, { method: "POST" });
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(responseDetail(response, payload));
        setAnalysis(payload as AnalysisResult);
      } catch (caught) {
        const message = caught instanceof Error ? caught.message : "L’analyse n’a pas pu être effectuée.";
        setError(`Le fichier a été importé, mais l’analyse a échoué : ${message}`);
      } finally {
        setAnalyzing(false);
        xhrRef.current = null;
      }
    };

    xhr.onerror = () => {
      setUploading(false);
      setError("Erreur réseau pendant l’import. Vérifiez la connexion puis réessayez.");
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
      <h2 id="upload-title" className="text-xl font-bold">Déposer un document</h2>
      <div className="alert-warning text-sm" role="note">
        Les fichiers sont envoyés au backend et peuvent être stockés sur son serveur. N’utilisez que des documents fictifs tant que le stockage sécurisé, la durée de conservation et la suppression n’ont pas été vérifiés.
      </div>
      <div
        onDragOver={(event) => { event.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`rounded border-2 border-dashed p-6 text-center ${dragOver ? "border-primary bg-primary-light" : "border-gray-300"}`}
      >
        <p>Glissez-déposez un fichier ici ou choisissez-le :</p>
        <label htmlFor="document-file" className="sr-only">Choisir un document à importer</label>
        <input
          id="document-file"
          type="file"
          accept={accept}
          aria-describedby="file-help"
          onChange={(event) => {
            const candidate = event.target.files?.[0];
            if (candidate && validate(candidate)) setFile(candidate);
          }}
          className="mt-2"
        />
        <p id="file-help" className="mt-2 text-xs text-gray-500">Formats acceptés : PDF, JPG, PNG — maximum 10 Mo</p>
      </div>

      {file && (
        <div className="space-y-2">
          <p className="text-sm">{file.name} ({(file.size / 1024 / 1024).toFixed(2)} Mo)</p>
          {uploading && (
            <div>
              <div
                role="progressbar"
                aria-label="Progression de l’import"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress}
                className="h-2 w-full rounded bg-gray-200"
              >
                <div className="h-2 rounded bg-primary" style={{ width: `${progress}%` }} />
              </div>
              <button type="button" onClick={handleCancel} className="btn-secondary mt-2">Annuler</button>
            </div>
          )}
          {!uploading && <button type="button" onClick={handleUpload} disabled={analyzing} className="btn-primary">Importer</button>}
        </div>
      )}

      {analyzing && <p role="status" aria-live="polite" className="text-sm text-gray-600">Analyse en cours...</p>}
      {analysis && (
        <div className="space-y-2" aria-live="polite">
          <h3 className="font-semibold">Résultats à vérifier</h3>
          {analysis.fields.map((field, index) => (
            <div key={`${field.field}-${index}`} className="rounded border p-2 text-sm">
              <span className="font-medium">{field.field} :</span> {field.value ?? "Non lu"}
              {field.needs_review && <span className="ml-2 text-xs text-warning">À vérifier</span>}
            </div>
          ))}
          {analysis.unread_fields.length > 0 && <p className="text-sm text-warning">Champs non lus : {analysis.unread_fields.join(", ")}</p>}
          <p className="text-xs text-gray-500">{analysis.disclaimer}</p>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </section>
  );
}
