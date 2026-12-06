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

beforeEach(() => { authedFetch.mockReset(); push.mockReset(); window.localStorage.clear(); });

const ORDER_TEXT = "Commande n° PO-TEST-042 de Exemple Import SARL, 500 kg — dattes, CIF Marseille. Contact : achats@example.com";
const FOLLOW_NONE = { pending: 0, to_send: 0, done: 0, last_done_at: null };

describe("New order file from pasted text", () => {
  it("creates the file from the text and opens it", async () => {
    setRoutes([{ method: "POST", path: "/api/dossiers/from-text", body: { dossier: dossier({ id: 9 }), filled: ["reference"], conflicts: [] } }]);
    renderWithProviders(<NewDossierPage />);
    expect(screen.getByRole("radio", { name: "Coller le texte de la commande" })).toBeChecked();
    expect(screen.getByText(/Le texte collé n’est pas conservé/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Texte de la commande"), { target: { value: ORDER_TEXT } });
    fireEvent.click(screen.getByRole("button", { name: "Créer le dossier à partir de ce texte" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/dossiers/9"));
    expect(lastBody("POST", "/api/dossiers/from-text")).toEqual({ text: ORDER_TEXT });
  });

  it("explains when nothing was recognised and does not navigate", async () => {
    setRoutes([{ method: "POST", path: "/api/dossiers/from-text", status: 422, body: { detail: { code: "nothing_to_import" } } }]);
    renderWithProviders(<NewDossierPage />);
    fireEvent.change(screen.getByLabelText("Texte de la commande"), { target: { value: "Bonjour" } });
    fireEvent.click(screen.getByRole("button", { name: "Créer le dossier à partir de ce texte" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Aucune information de commande n’a été reconnue");
    expect(push).not.toHaveBeenCalled();
  });

  it("refuses an empty text without calling the API", () => {
    renderWithProviders(<NewDossierPage />);
    fireEvent.click(screen.getByRole("button", { name: "Créer le dossier à partir de ce texte" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Collez d’abord le texte de la commande.");
    expect(authedFetch).not.toHaveBeenCalled();
  });
});

describe("Order progress", () => {
  it("never changes the status by itself and applies a suggestion only on click", async () => {
    setRoutes([
      { path: "/api/dossiers/5", body: dossier({ suggested_status: "ready_for_review", follow_ups: FOLLOW_NONE }) },
      { method: "PATCH", path: "/api/dossiers/5", body: dossier({ status: "ready_for_review", version: 4, follow_ups: FOLLOW_NONE }) },
    ]);
    renderWithProviders(<DossierPage />);
    expect(await screen.findByText(/Suggestion : « Prêt à vérifier »/)).toBeInTheDocument();
    expect(calls("PATCH", "/api/dossiers/5")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Appliquer la suggestion" }));
    await waitFor(() => expect(lastBody("PATCH", "/api/dossiers/5")).toEqual({ version: 3, status: "ready_for_review" }));
  });

  it("shows follow-ups honestly and proposes waiting for the customer after a declared send", async () => {
    setRoutes([{ path: "/api/dossiers/5", body: dossier({ follow_ups: { pending: 1, to_send: 1, done: 1, last_done_at: "2027-01-05T09:00:00Z" } }) }]);
    renderWithProviders(<DossierPage />);
    expect(await screen.findByText("À valider : 1")).toBeInTheDocument();
    expect(screen.getByText("Approuvées, à envoyer vous-même : 1")).toBeInTheDocument();
    expect(screen.getByText("Envoyées par vous : 1")).toBeInTheDocument();
    expect(screen.getByText(/Copilote PME n’envoie aucun message/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Passer en « En attente du client »" })).toBeInTheDocument();
  });

  it("saves a status chosen in the list", async () => {
    setRoutes([
      { path: "/api/dossiers/5", body: dossier({ follow_ups: FOLLOW_NONE }) },
      { method: "PATCH", path: "/api/dossiers/5", body: dossier({ status: "shipped", version: 4, follow_ups: FOLLOW_NONE }) },
    ]);
    renderWithProviders(<DossierPage />);
    const select = await screen.findByLabelText("Statut du dossier");
    expect(screen.getByRole("button", { name: "Enregistrer le statut" })).toBeDisabled();
    fireEvent.change(select, { target: { value: "shipped" } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer le statut" }));
    await waitFor(() => expect(lastBody("PATCH", "/api/dossiers/5")).toEqual({ version: 3, status: "shipped" }));
  });

  it("completes an existing file from pasted text and lists conflicts without overwriting", async () => {
    const updated = dossier({ version: 4, follow_ups: FOLLOW_NONE });
    setRoutes([
      { path: "/api/dossiers/5", body: dossier({ follow_ups: FOLLOW_NONE }) },
      { method: "POST", path: "/api/dossiers/5/import-text", body: { dossier: updated, filled: ["client_contact"], conflicts: [{ field: "reference", current: "CMD-TEST-001", found: "PO-TEST-042" }] } },
    ]);
    renderWithProviders(<DossierPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Compléter à partir d’un texte collé" }));
    fireEvent.change(screen.getByLabelText("Texte de la commande"), { target: { value: ORDER_TEXT } });
    fireEvent.click(screen.getByRole("button", { name: "Compléter le dossier" }));
    expect(await screen.findByText(/Éléments repris, à vérifier : Contact du client/)).toBeInTheDocument();
    expect(screen.getByText(/Référence de commande : actuellement « CMD-TEST-001 », trouvé « PO-TEST-042 »/)).toBeInTheDocument();
  });
});

describe("Order list", () => {
  it("shows the three steps and follow-up information", async () => {
    setRoutes([{ path: "/api/dossiers", body: { items: [dossier({ follow_ups: { pending: 1, to_send: 0, done: 1, last_done_at: "2027-01-05T09:00:00Z" } })], total: 1, page: 1, page_size: 20 } }]);
    renderWithProviders(<DossiersPage />);
    expect(screen.getByText("Suivre une commande export en trois étapes")).toBeInTheDocument();
    expect(await screen.findByText("Relances en cours : 1")).toBeInTheDocument();
    expect(screen.getByText(/Dernière relance :/)).toBeInTheDocument();
  });

  it("has every new text in French, English and Arabic", () => {
    const { messages } = require("../lib/i18n");
    const { ordersFr } = require("../lib/i18n-orders");
    for (const key of Object.keys(ordersFr)) {
      for (const locale of ["fr", "en", "ar"]) expect(messages[locale][key]).toBeTruthy();
    }
    for (const status of ["to_complete", "ready_for_review", "waiting_customer", "ready_to_ship", "shipped", "closed", "cancelled"]) {
      for (const locale of ["fr", "en", "ar"]) expect(messages[locale][`dossiers.status.${status}`]).toBeTruthy();
    }
  });
});
