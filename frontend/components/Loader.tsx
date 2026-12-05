"use client";

export function Loader() {
  return (
    <div role="status" aria-live="polite" aria-label="Chargement" className="flex items-center justify-center p-4">
      <span className="sr-only">Chargement...</span>
      <div aria-hidden="true" className="h-8 w-8 animate-spin rounded-full border-b-2 border-blue-600" />
    </div>
  );
}
