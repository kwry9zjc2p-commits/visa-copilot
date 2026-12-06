import React from "react";
import { render } from "@testing-library/react";
import { LocaleProvider } from "../context/LocaleContext";
import { ToastProvider } from "../context/ToastContext";

export function renderWithProviders(element: React.ReactNode) {
  return render(
    <LocaleProvider>
      <ToastProvider>{element}</ToastProvider>
    </LocaleProvider>,
  );
}

export function jsonResponse(status: number, body: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body } as unknown as Response;
}

/** Minimal XMLHttpRequest double that answers asynchronously with the configured status/body. */
export class FakeXHR {
  static next: { status: number; body: string } = { status: 200, body: "{}" };
  static instances: FakeXHR[] = [];
  status = 0;
  responseText = "";
  withCredentials = false;
  method = "";
  url = "";
  upload: { onprogress: ((event: ProgressEvent) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  constructor() { FakeXHR.instances.push(this); }
  open(method: string, url: string) { this.method = method; this.url = url; }
  send() {
    setTimeout(() => {
      this.status = FakeXHR.next.status;
      this.responseText = FakeXHR.next.body;
      this.onload?.();
    }, 0);
  }
  abort() { this.onabort?.(); }
}
