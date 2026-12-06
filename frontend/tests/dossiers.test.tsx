import React from "react";
import { screen, fireEvent, waitFor, within } from "@testing-library/react";
import { renderWithProviders, jsonResponse } from "./testUtils";

const push = jest.fn();
let routeId = "5";
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: jest.fn(), refresh: jest.fn() }),
  usePathname: () => "/dossiers",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({ id: routeId }),
}));
jest.mock("next/link", () => ({ __esModule: true, default: ({ href, children, ...rest }: any) => <a href={href} {...rest}>{children}</a> }));
jest.mock("../lib/auth", () => ({ authedFetch: jest.fn() }));
const { authedFetch } = require("../lib/auth");

import DossiersPage from "../app/dossiers/page";
import NewDossierPage from "../app/dossiers/new/page";
import DossierPage from "../app/dossiers/[id]/page";
import ApprovalsPage from "../app/approvals/page";

type Route = { method?: string; path: string; status?: number; body: unknown };
let routes: Route[] = [];
function setRoutes(list: Route[]) {
  routes = list;
  authedFetch.mockImplementation(async (url: string, init?: RequestInit) => {
    const { pathname, search } = new URL(url);
    const method = init?.method ?? "GET";
    const hit = routes.find((r) => (r.method ?? "GET") === method && (r.path === pathname || r.path === pathname + search));
    if (!hit) return jsonResponse(404, { detail: "not mocked" });
    return jsonResponse(hit.status ?? 200, hit.body);
  });
}
function calls(method: string, path: string) {
  return authedFetch.mock.calls.filter(([url, init]: [string, RequestInit | undefined]) => (init?.method ?? "GET") === method && new URL(url).pathname === path);
}
function lastBody(method: string, path: string) {
  const list = calls(method, path);
  return JSON.parse(list[list.length - 1][1].body as string);
}

const EMPTY_FIELDS = {
  reference: null, client_name: null, client_contact: null, order_date: null, requested_date: null, destination: null,
  incoterm: null, incoterm_place: null, currency: null, total_amount: null, payment_terms: null, notes: null,
};
function dossier(over: Record<string, unknown> = {}) {
  return {
    id: 5, kind: "order", status: "to_complete", fields: { ...EMPTY_FIELDS, reference: "CMD-TEST-001", client_name: "Client Fictif SARL" },
    field_meta: { reference: { source: "manual", confirmed: true }, client_name: { source: "manual", confirmed: true } },
    items: [], checklist: [], documents: [], fields_to_review: [], empty_fields: [], checklist_open: 0, version: 3,
    source_run_id: null, archived_at: null, created_at: "2027-01-02T10:00:00Z", updated_at: "2027-01-02T10:00:00Z", actions: [],
    ...over,
  };
}

const { messages } = require("../lib/i18n");
const STALE = messages.fr["dossiers.info.stale"];

beforeEach(() => { authedFetch.mockReset(); push.mockReset(); window.localStorage.clear(); });

describe("Dossiers list", () => {
  it("shows an error with retry instead of a false empty state", async () => {
    setRoutes([{ path: "/api/dossiers", status: 500, body: { detail: { code: "server_error" } } }]);
    renderWithProviders(<DossiersPage />);
    expect(await screen.findByText("Impossible de charger les dossiers pour le moment.")).toBeInTheDocument();
    expect(screen.queryByText("Aucun dossier pour l’instant.")).not.toBeInTheDocument();
    setRoutes([{ path: "/api/dossiers", body: { items: [dossier()], total: 1, page: 1, page_size: 20 } }]);
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByText("CMD-TEST-001")).toBeInTheDocument();
  });

  it("shows the real empty state and sends filters to the API", async () => {
    setRoutes([{ path: "/api/dossiers", body: { items: [], total: 0, page: 1, page_size: 20 } }]);
    renderWithProviders(<DossiersPage />);
    expect(await screen.findByText("Aucun dossier pour l’instant.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Statut"), { target: { value: "shipped" } });
    await waitFor(() => expect(authedFetch.mock.calls.some(([url]: [string]) => url.includes("status=shipped"))).toBe(true));
    expect(await screen.findByText("Aucun dossier ne correspond à ces critères.")).toBeInTheDocument();
  });
});

describe("New dossier", () => {
  it("creates a dossier with only the known fields and shows field errors", async () => {
    setRoutes([{ method: "POST", path: "/api/dossiers", status: 422, body: { detail: { code: "invalid_field", field: "total_amount", reason: "ambiguous_number" } } }]);
    renderWithProviders(<NewDossierPage />);
    fireEvent.click(screen.getByRole("radio", { name: "Saisir manuellement" }));
    fireEvent.change(screen.getByLabelText(/Référence de commande/), { target: { value: "CMD-TEST-002" } });
    fireEvent.change(screen.getByLabelText(/Montant total/), { target: { value: "1,500" } });
    fireEvent.click(screen.getByRole("button", { name: "Créer le dossier" }));
    expect(await screen.findByText(/Nombre ambigu/)).toBeInTheDocument();
    const body = lastBody("POST", "/api/dossiers");
    expect(body.fields).toEqual({ reference: "CMD-TEST-002", total_amount: "1,500" });
    expect(push).not.toHaveBeenCalled();

    setRoutes([{ method: "POST", path: "/api/dossiers", status: 201, body: dossier({ id: 9 }) }]);
    fireEvent.change(screen.getByLabelText(/Montant total/), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Créer le dossier" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/dossiers/9"));
    expect(lastBody("POST", "/api/dossiers").fields).toEqual({ reference: "CMD-TEST-002" });
  });
});

describe("Dossier detail", () => {
  const analysed = dossier({
    fields: { ...EMPTY_FIELDS, reference: "CMD-TEST-001", requested_date: null, incoterm: "FOB" },
    field_meta: {
      reference: { source: "manual", confirmed: true },
      incoterm: { source: "text", confirmed: false, needs_review: true, run_id: 4 },
      requested_date: { source: "text", confirmed: false, needs_review: true, reason: "ambiguous_date", candidates: ["05/06/2027"] },
    },
    fields_to_review: ["incoterm", "requested_date"],
    source_run_id: 4,
  });

  it("shows provenance, ambiguity and lets the user confirm an analysed value", async () => {
    routeId = "5";
    setRoutes([
      { path: "/api/dossiers/5", body: analysed },
      { method: "POST", path: "/api/dossiers/5/confirm", body: dossier({ fields: analysed.fields, field_meta: { ...analysed.field_meta, incoterm: { source: "text", confirmed: true } }, fields_to_review: ["requested_date"], version: 4 }) },
    ]);
    renderWithProviders(<DossierPage />);
    expect(await screen.findAllByText("Texte analysé")).not.toHaveLength(0);
    expect(screen.getByText(/05\/06\/2027/)).toBeInTheDocument();
    expect(screen.getByText("La date est ambiguë (jour et mois).")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Confirmer cette valeur" })[0]);
    await waitFor(() => expect(calls("POST", "/api/dossiers/5/confirm")).toHaveLength(1));
    expect(lastBody("POST", "/api/dossiers/5/confirm")).toEqual({ version: 3, fields: ["incoterm"] });
    expect(await screen.findByText("Valeurs confirmées")).toBeInTheDocument();
  });

  it("explains a stale version conflict", async () => {
    setRoutes([
      { path: "/api/dossiers/5", body: analysed },
      { method: "POST", path: "/api/dossiers/5/confirm", status: 409, body: { detail: { code: "stale_version" } } },
    ]);
    renderWithProviders(<DossierPage />);
    fireEvent.click((await screen.findAllByRole("button", { name: "Confirmer cette valeur" }))[0]);
    expect(await screen.findByText(STALE)).toBeInTheDocument();
    // The latest version is reloaded rather than overwriting someone else's change.
    expect(calls("GET", "/api/dossiers/5").length).toBeGreaterThanOrEqual(2);
  });

  it("shows a retryable error when the dossier cannot be loaded", async () => {
    setRoutes([{ path: "/api/dossiers/5", status: 503, body: {} }]);
    renderWithProviders(<DossierPage />);
    expect(await screen.findByText("Impossible de charger ce dossier pour le moment.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
  });
});

describe("Approvals with manual completion", () => {
  const approved = {
    id: 11, automation_id: null, automation_name: null, run_id: null, dossier_id: 5, dossier_reference: "CMD-TEST-001", dossier_outdated: false,
    type: "send_email", payload: { label: "Relance", kind: "missing_documents", to: "achats@example.com", subject: "Pièces manquantes", body: "Bonjour" },
    status: "approved", execution: "manual_required", state: "approved_todo", decided_at: "2027-01-03T09:00:00Z", done_at: null, done_by: null, created_at: null,
  };

  it("marks an approved action as done manually after confirmation, never as sent", async () => {
    setRoutes([
      { path: "/api/actions?status=todo", body: [approved] },
      { path: "/api/actions?status=pending", body: [] },
      { method: "POST", path: "/api/actions/11/complete", body: { ...approved, execution: "done_manually", state: "done_manually", done_at: "2027-01-03T10:00:00Z", done_by: "test@example.com" } },
    ]);
    renderWithProviders(<ApprovalsPage />);
    expect(await screen.findByText("Aucune action n’attend votre validation.")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("À effectuer"));
    expect(await screen.findByText("Pièces manquantes")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /CMD-TEST-001/ })).toHaveAttribute("href", "/dossiers/5");
    fireEvent.click(screen.getByRole("button", { name: "Marquer comme effectué" }));
    expect(calls("POST", "/api/actions/11/complete")).toHaveLength(0);
    const group = screen.getByText(/Confirmez-vous avoir effectué/).closest("[role=group]") as HTMLElement;
    fireEvent.click(within(group).getByRole("button", { name: /Oui/ }));
    expect(await screen.findAllByText("Effectué manuellement")).not.toHaveLength(0);
    expect(screen.getByText(/test@example.com/)).toBeInTheDocument();
    expect(screen.queryByText(/envoyé automatiquement/i)).not.toBeInTheDocument();
  });

  it("lets the user edit a pending draft before approving", async () => {
    const pending = { ...approved, status: "pending", execution: "not_executed", state: "to_validate", decided_at: null };
    setRoutes([
      { path: "/api/actions?status=pending", body: [pending] },
      { method: "PATCH", path: "/api/actions/11", body: { ...pending, payload: { ...pending.payload, subject: "Objet corrigé" } } },
    ]);
    renderWithProviders(<ApprovalsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Modifier le brouillon" }));
    fireEvent.change(screen.getByLabelText("Objet"), { target: { value: "Objet corrigé" } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer le brouillon" }));
    expect(await screen.findByText("Objet corrigé")).toBeInTheDocument();
    expect(lastBody("PATCH", "/api/actions/11")).toMatchObject({ subject: "Objet corrigé", to: "achats@example.com" });
  });
});
