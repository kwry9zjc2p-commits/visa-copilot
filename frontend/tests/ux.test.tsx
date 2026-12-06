import React from "react";
import { screen, fireEvent, waitFor } from "@testing-library/react";
import { renderWithProviders, jsonResponse } from "./testUtils";

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), refresh: jest.fn() }),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({ id: "7" }),
}));
jest.mock("next/link", () => ({ __esModule: true, default: ({ href, children, ...rest }: any) => <a href={href} {...rest}>{children}</a> }));
jest.mock("../lib/auth", () => ({ authedFetch: jest.fn() }));
const { authedFetch } = require("../lib/auth");

import { NextSteps } from "../components/NextSteps";
import { RunResult } from "../components/RunResult";
import { DocumentLibrary } from "../components/DocumentLibrary";
import ApprovalsPage from "../app/approvals/page";

type Route = { path: string; status?: number; body: unknown };
function setRoutes(routes: Route[]) {
  authedFetch.mockImplementation(async (url: string) => {
    const { pathname, search } = new URL(url);
    const hit = routes.find((r) => r.path === pathname + search || r.path === pathname);
    return hit ? jsonResponse(hit.status ?? 200, hit.body) : jsonResponse(404, {});
  });
}
const requested = () => authedFetch.mock.calls.map(([url]: [string]) => { const u = new URL(url); return u.pathname + u.search; });

const automation = (over: Record<string, unknown>) => ({
  id: 1, name: "Devis fictif", description: "", template: { id: "quote_reply", sector: "exporter", title: "Devis", description: "", example: "" },
  status: "draft", trigger: null, pending_actions: 0, created_at: null, updated_at: null, approved_at: null, ...over,
});

beforeEach(() => { authedFetch.mockReset(); window.history.pushState({}, "", "/"); });

describe("Dashboard next steps", () => {
  it("lists real counts, marks urgent items with text and never shows 0 for a failed count", async () => {
    setRoutes([
      { path: "/api/actions?status=todo", status: 500, body: {} },
      { path: "/api/dossiers?review=true&page_size=1", body: { items: [], total: 3, page: 1, page_size: 1 } },
    ]);
    renderWithProviders(<NextSteps automations={[automation({ id: 4, status: "configured" }) as any, automation({ id: 5, status: "active" }) as any]} pending={2} />);
    expect(screen.getByText("Actions en attente de votre validation : 2")).toBeInTheDocument();
    expect(screen.getAllByText("Action requise").length).toBeGreaterThan(0);
    expect(await screen.findByText("Dossiers avec des données à vérifier : 3")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Dossiers avec des données à vérifier/ })).toHaveAttribute("href", "/dossiers?review=1");
    expect(screen.getByText("information indisponible")).toBeInTheDocument();
    expect(screen.queryByText(/à effectuer vous-même : 0/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Devis fictif — tester sur un exemple" })).toHaveAttribute("href", "/automations/4");

    setRoutes([
      { path: "/api/actions?status=todo", body: [{}] },
      { path: "/api/dossiers?review=true&page_size=1", body: { items: [], total: 3, page: 1, page_size: 1 } },
    ]);
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByText("Actions approuvées à effectuer vous-même : 1")).toBeInTheDocument();
  });

  it("says nothing is waiting only when every count loaded", async () => {
    setRoutes([
      { path: "/api/actions?status=todo", body: [] },
      { path: "/api/dossiers?review=true&page_size=1", body: { items: [], total: 0, page: 1, page_size: 1 } },
    ]);
    renderWithProviders(<NextSteps automations={[]} pending={0} />);
    expect(screen.queryByText("Rien ne vous attend pour le moment.")).not.toBeInTheDocument();
    expect(await screen.findByText("Rien ne vous attend pour le moment.")).toBeInTheDocument();
  });
});

describe("Approvals tabs", () => {
  const base = { automation_id: 7, automation_name: "Devis export", run_id: 1, dossier_id: null, dossier_reference: null, dossier_outdated: false, type: "send_email", decided_at: null, done_at: null, done_by: null, created_at: null };
  it("opens the tab requested by the dashboard link", async () => {
    window.history.pushState({}, "", "/approvals?filter=todo");
    setRoutes([
      { path: "/api/actions?status=pending", body: [] },
      { path: "/api/actions?status=todo", body: [{ ...base, id: 2, payload: { label: "Relance", subject: "Relance fictive", body: "Bonjour" }, status: "approved", execution: "manual_required", state: "approved_todo" }] },
    ]);
    renderWithProviders(<ApprovalsPage />);
    expect(await screen.findByText("Relance fictive")).toBeInTheDocument();
    expect(requested()).toContain("/api/actions?status=todo");
    expect(screen.getByLabelText("À effectuer")).toBeChecked();
    expect(screen.getByText(/rien n’a été envoyé ni modifié/)).toBeInTheDocument();
  });

  it("groups the full history by real status", async () => {
    setRoutes([
      { path: "/api/actions?status=pending", body: [] },
      { path: "/api/actions?status=all", body: [
        { ...base, id: 3, payload: { subject: "Sujet A", body: "x" }, status: "rejected", execution: "not_executed", state: "rejected" },
        { ...base, id: 4, payload: { subject: "Sujet B", body: "x" }, status: "approved", execution: "done_manually", state: "done_manually", done_at: "2027-01-01T10:00:00Z" },
      ] },
    ]);
    renderWithProviders(<ApprovalsPage />);
    await screen.findByText("Aucune action n’attend votre validation.");
    fireEvent.click(screen.getByLabelText("Toutes"));
    expect(await screen.findByRole("heading", { name: /Effectué manuellement/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Rejeté/ })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /À valider/ })).not.toBeInTheDocument();
  });
});

describe("Run result", () => {
  it("summarises values to check and explains where to correct them", () => {
    renderWithProviders(<RunResult correctionHint output={{
      fields: [
        { key: "customer", label: "Client", value: "Client Fictif", confidence: 0.5, needs_review: true },
        { key: "deadline", label: "Date limite", value: null, confidence: 0, needs_review: true },
      ],
      missing: [], record: null, draft: null, documents: null, category: null, warnings: [], proposed_actions: [],
    } as any} />);
    expect(screen.getByText("À vérifier : 1 · Non trouvées : 1")).toBeInTheDocument();
    expect(screen.getByText(/créez un dossier à partir de ce résultat/)).toBeInTheDocument();
  });
});

describe("Document library statuses", () => {
  it("shows the stored analysis status and the no-authenticity note", async () => {
    authedFetch.mockResolvedValue(jsonResponse(200, [
      { id: "a1", filename: "facture-fictive.pdf", mime_type: "application/pdf", size: 2048, uploaded_at: "2027-01-01T10:00:00Z", analysis_status: "unavailable", dossier_ids: [1] },
      { id: "b2", filename: "photo.png", mime_type: "image/png", size: 2048, uploaded_at: null, analysis_status: "needs_review", dossier_ids: [] },
    ]));
    renderWithProviders(<DocumentLibrary />);
    expect(await screen.findByText("Analyse indisponible")).toBeInTheDocument();
    expect(screen.getByText("Analyse disponible — vérification manuelle requise")).toBeInTheDocument();
    expect(screen.getByText(/Aucune vérification d’authenticité/)).toBeInTheDocument();
    expect(screen.getByText("Joint à 1 dossier(s)")).toBeInTheDocument();
  });
});
