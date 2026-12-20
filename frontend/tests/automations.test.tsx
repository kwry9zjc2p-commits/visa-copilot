import React from "react";
import { screen, fireEvent, waitFor, within } from "@testing-library/react";
import { renderWithProviders, jsonResponse } from "./testUtils";

const push = jest.fn();
let searchParams = new URLSearchParams();
let routeId = "7";
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: jest.fn(), refresh: jest.fn() }),
  usePathname: () => "/",
  useSearchParams: () => searchParams,
  useParams: () => ({ id: routeId }),
}));
jest.mock("next/link", () => ({ __esModule: true, default: ({ href, children, ...rest }: any) => <a href={href} {...rest}>{children}</a> }));
jest.mock("../lib/auth", () => ({ authedFetch: jest.fn() }));
const { authedFetch } = require("../lib/auth");

import DashboardPage from "../app/page";
import AutomationListPage from "../app/automations/page";
import NewAutomationPage from "../app/automations/new/page";
import AutomationPage from "../app/automations/[id]/page";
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

const QUOTE = { id: "quote_reply", sector: "exporter", title: "Répondre à une demande de devis", description: "Prépare un brouillon de devis.", example: "Quand je reçois une demande de devis, prépare une réponse et mets à jour mon suivi." };
const ORDER = { id: "order_extraction", sector: "exporter", title: "Extraire une commande", description: "Organise les informations.", example: "Extrais les informations des bons de commande." };
const CATALOG = {
  sectors: [
    { id: "exporter", status: "available", label: "Entreprise exportatrice", templates: [QUOTE, ORDER] },
    { id: "law_firm", status: "limited", label: "Cabinet juridique", templates: [] },
    { id: "agency", status: "coming_soon", label: "Agence", templates: [] },
    { id: "other", status: "coming_soon", label: "Autre", templates: [] },
  ],
  limits: { description: 1000, input: 8000 },
};
const PROFILE = { email: "personne@example.com", is_admin: false, mfa_enabled: false, business_sector: "exporter" };

const OUTPUT = {
  fields: [
    { key: "customer", label: "Client", value: "Société Exemple Import", confidence: 0.9, needs_review: false },
    { key: "deadline", label: "Date limite", value: null, confidence: 0, needs_review: true },
  ],
  missing: ["Date limite"],
  record: null,
  draft: { subject: "Votre demande de devis", body: "Bonjour,\nPrix : [À COMPLÉTER PAR VOS SOINS]", language: "fr" },
  documents: null,
  category: null,
  warnings: ["prices_not_filled"],
  proposed_actions: [{ type: "send_email", label: "Envoyer la réponse", requires_approval: true, payload: { to: "achats@example.com" } }],
};

function detail(overrides: Record<string, unknown> = {}) {
  return {
    id: 7, name: "Devis export", description: "Quand je reçois une demande de devis, prépare une réponse.", template: QUOTE,
    status: "configured", trigger: null, pending_actions: 0, created_at: null, updated_at: null, approved_at: null,
    questions: [
      { id: "reply_language", type: "choice", required: true, label: "Langue de la réponse", options: [{ value: "fr", label: "Français" }, { value: "en", label: "Anglais" }] },
      { id: "signature", type: "text", required: true, label: "Signature" },
    ],
    answers: { reply_language: "fr", signature: "" },
    answers_saved: true,
    proposal: { steps: [{ id: "s1", kind: "approval", label: "Validation avant envoi", connection: null }], connections: [{ id: "email", label: "Messagerie", kind: "external", status: "not_available" }], permissions: ["Lire le texte collé"], forbidden: ["Envoyer sans validation"], approvals: ["Envoi du courriel"] },
    missing_integrations: [], activation_blockers: ["not_tested", "not_approved", "no_trigger"], last_test: null, test_is_current: false,
    ...overrides,
  };
}

beforeEach(() => {
  jest.clearAllMocks();
  window.localStorage.clear();
  searchParams = new URLSearchParams();
  routeId = "7";
});

describe("Dashboard", () => {
  it("asks for the business sector first and saves it", async () => {
    setRoutes([
      { path: "/api/profile", body: { ...PROFILE, business_sector: null } },
      { path: "/api/catalog", body: CATALOG },
      { path: "/api/automations", body: [] },
      { path: "/api/actions", body: [] },
      { method: "POST", path: "/api/profile/sector", body: { business_sector: "exporter" } },
    ]);
    renderWithProviders(<DashboardPage />);
    expect(await screen.findByRole("heading", { name: "Quelle est votre activité ?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer mon activité" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Choisissez une activité.");
    fireEvent.click(screen.getByLabelText(/Agence/));
    expect(screen.getByText(/Aucune automatisation n’est encore disponible pour cette activité/)).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText(/Entreprise exportatrice/));
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer mon activité" }));
    await waitFor(() => expect(calls("POST", "/api/profile/sector")).toHaveLength(1));
    expect(JSON.parse(calls("POST", "/api/profile/sector")[0][1].body)).toEqual({ business_sector: "exporter" });
  });

  it("shows the empty overview, a clear create action and collapsed guardrails", async () => {
    setRoutes([
      { path: "/api/profile", body: PROFILE },
      { path: "/api/catalog", body: CATALOG },
      { path: "/api/automations", body: [] },
      { path: "/api/actions", body: [] },
    ]);
    renderWithProviders(<DashboardPage />);
    expect(await screen.findByText("Aucune automatisation pour l’instant.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Créer ma première automatisation" })).toHaveAttribute("href", "/automations/new");
    expect(screen.getByText("Garde-fous").closest("details")).not.toHaveAttribute("open");
    expect(screen.getByRole("link", { name: "Créer un dossier" })).toHaveAttribute("href", "/dossiers/new");
    expect(screen.queryByRole("link", { name: `Commencer : ${QUOTE.title}` })).not.toBeInTheDocument();
  });

  it("summarizes real automation and approval counts in the workspace snapshot", async () => {
    setRoutes([
      { path: "/api/profile", body: PROFILE },
      { path: "/api/catalog", body: CATALOG },
      { path: "/api/automations", body: [
        { ...detail(), id: 1, name: "Workflow actif", status: "active" },
        { ...detail(), id: 2, name: "Workflow en préparation", status: "draft" },
      ] },
      { path: "/api/actions?status=pending", body: [{ id: 1 }, { id: 2 }] },
      { path: "/api/actions?status=todo", body: [] },
      { path: "/api/dossiers?review=true&page_size=1", body: { items: [], total: 0, page: 1, page_size: 1 } },
    ]);

    renderWithProviders(<DashboardPage />);

    const snapshot = await screen.findByRole("region", { name: "Votre espace de travail" });
    expect(within(snapshot).getByRole("heading", { name: "Automatisations" })).toBeInTheDocument();
    expect(within(snapshot).getByRole("heading", { name: "En activité" })).toBeInTheDocument();
    expect(within(snapshot).getByRole("heading", { name: "Validations" })).toBeInTheDocument();
    expect(within(snapshot).getAllByText("2")).toHaveLength(2);
    expect(within(snapshot).getByText("1")).toBeInTheDocument();
    expect(within(snapshot).getByRole("link")).toHaveAttribute("href", "/approvals");
  });

  it("filters workflows locally and supports keyboard navigation between tabs", async () => {
    setRoutes([
      { path: "/api/automations", body: [
        { ...detail(), id: 7, name: "Devis actif", status: "active", trigger: { mode: "on_demand" } },
        { ...detail(), id: 8, name: "Commande à tester", status: "configured" },
        { ...detail(), id: 9, name: "Archive en pause", status: "paused" },
      ] },
    ]);
    renderWithProviders(<AutomationListPage />);
    const allTab = await screen.findByRole("tab", { name: /Toutes/ });
    expect(allTab).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Devis actif")).toBeInTheDocument();
    expect(screen.getByText("Commande à tester")).toBeInTheDocument();
    const activeTab = screen.getByRole("tab", { name: /Actives/ });
    fireEvent.click(activeTab);
    expect(activeTab).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Devis actif")).toBeInTheDocument();
    expect(screen.queryByText("Commande à tester")).not.toBeInTheDocument();
    fireEvent.keyDown(activeTab, { key: "ArrowRight" });
    expect(screen.getByRole("tab", { name: /En pause/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Archive en pause")).toBeInTheDocument();
    expect(calls("GET", "/api/automations")).toHaveLength(1);
  });

  it("pauses every active automation after an explicit confirmation", async () => {
    setRoutes([
      { path: "/api/automations", body: [{ ...detail(), status: "active", trigger: { mode: "on_demand" }, pending_actions: 2 }] },
      { method: "POST", path: "/api/automations/pause-all", body: { paused: 1 } },
    ]);
    renderWithProviders(<AutomationListPage />);
    expect(await screen.findByText("Devis export")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Tout suspendre" }));
    expect(calls("POST", "/api/automations/pause-all")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Oui, tout suspendre" }));
    expect(await screen.findByText("Automatisations suspendues : 1")).toBeInTheDocument();
  });

  it("shows a friendly error with retry and never the raw detail", async () => {
    setRoutes([{ path: "/api/profile", status: 500, body: { detail: "Traceback sqlalchemy" } }]);
    renderWithProviders(<DashboardPage />);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Impossible de charger vos automatisations");
    expect(alert).not.toHaveTextContent("Traceback");
    expect(within(alert).getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
  });
});

describe("Automation builder", () => {
  const base = [
    { path: "/api/profile", body: PROFILE },
    { path: "/api/catalog", body: CATALOG },
  ];

  it("validates the description before analysing", async () => {
    setRoutes(base);
    renderWithProviders(<NewAutomationPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Analyser ma demande" }));
    expect(screen.getByText("Décrivez la tâche à automatiser.")).toBeInTheDocument();
    expect(screen.getByLabelText("Que voulez-vous automatiser ?")).toHaveFocus();
  });

  it("says clearly when a request is out of scope and lists what is supported", async () => {
    setRoutes([...base, { method: "POST", path: "/api/automations/match", body: { status: "out_of_scope", reason: "payments" } }]);
    renderWithProviders(<NewAutomationPage />);
    fireEvent.change(await screen.findByLabelText("Que voulez-vous automatiser ?"), { target: { value: "Paye mes fournisseurs chaque mois" } });
    fireEvent.click(screen.getByRole("button", { name: "Analyser ma demande" }));
    expect(await screen.findByRole("heading", { name: "Cette demande sort du périmètre actuel" })).toBeInTheDocument();
    expect(screen.getByText(/paiements et virements ne sont pas pris en charge/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: `Choisir : ${ORDER.title}` }));
    expect(screen.getByRole("heading", { name: "Nous pouvons préparer cette automatisation" })).toBeInTheDocument();
  });

  it("creates the matched automation and opens it", async () => {
    setRoutes([
      ...base,
      { method: "POST", path: "/api/automations/match", body: { status: "matched", template_id: "quote_reply", template: QUOTE, alternatives: [] } },
      { method: "POST", path: "/api/automations", body: detail({ id: 12 }) },
    ]);
    renderWithProviders(<NewAutomationPage />);
    fireEvent.click(await screen.findByRole("button", { name: `Utiliser cet exemple : ${QUOTE.title}` }));
    fireEvent.click(screen.getByRole("button", { name: "Analyser ma demande" }));
    expect(await screen.findByText(`Votre demande correspond à : ${QUOTE.title}.`)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Créer et préciser les règles" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/automations/12"));
    expect(JSON.parse(calls("POST", "/api/automations")[0][1].body)).toEqual({ template_id: "quote_reply", description: QUOTE.example, name: QUOTE.title });
  });
});

describe("Automation detail", () => {
  it("maps a server-side field error to the right question", async () => {
    setRoutes([
      { path: "/api/automations/7", body: detail() },
      { path: "/api/catalog", body: CATALOG },
      { path: "/api/automations/7/runs", body: [] },
      { method: "POST", path: "/api/automations/7/answers", status: 422, body: { detail: { code: "invalid_answer", field: "reply_language", reason: "invalid" } } },
    ]);
    renderWithProviders(<AutomationPage />);
    fireEvent.change(await screen.findByLabelText("Signature"), { target: { value: "Service export" } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer les règles" }));
    expect(await screen.findByText("Cette valeur n’est pas valide.")).toBeInTheDocument();
  });

  it("runs a test on a fictitious sample and shows the preview with approval-required actions", async () => {
    setRoutes([
      { path: "/api/automations/7", body: detail() },
      { path: "/api/catalog", body: CATALOG },
      { path: "/api/automations/7/runs", body: [] },
      { method: "POST", path: "/api/automations/7/test", body: { id: 1, kind: "test", status: "needs_review", input_excerpt: "x", output: OUTPUT, created_at: null } },
    ]);
    renderWithProviders(<AutomationPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Lancer le test" }));
    expect(screen.getByText("Collez un texte d’exemple à tester.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Insérer un exemple fictif" }));
    expect((screen.getByLabelText("Texte d’exemple") as HTMLTextAreaElement).value).toMatch(/example\.com/);
    fireEvent.click(screen.getByRole("button", { name: "Lancer le test" }));
    expect(await screen.findByText("Aperçu uniquement : rien n’a été envoyé ni modifié.")).toBeInTheDocument();
    expect(screen.getByText("Société Exemple Import")).toBeInTheDocument();
    expect(screen.getByText(/Les prix ne sont jamais inventés/)).toBeInTheDocument();
    expect(screen.getByText("Actions proposées — validation requise")).toBeInTheDocument();
    expect(screen.getByText("achats@example.com")).toBeInTheDocument();
  });

  it("warns that scheduled and event modes need working integrations and blocks activation", async () => {
    setRoutes([
      { path: "/api/automations/7", body: detail({ status: "approved", approved_at: "2027-01-01T10:00:00Z", test_is_current: true, trigger: { mode: "event", event: "new_email" }, missing_integrations: [{ id: "email", label: "Messagerie" }], activation_blockers: ["integration_required"] }) },
      { path: "/api/catalog", body: CATALOG },
      { path: "/api/automations/7/runs", body: [] },
    ]);
    renderWithProviders(<AutomationPage />);
    expect(await screen.findByText(/nécessite une intégration fonctionnelle avec : Messagerie/)).toBeInTheDocument();
    expect(screen.getByText(/ne peut pas agir dans votre messagerie, votre CRM ou vos documents/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Activer" })).toBeDisabled();
    expect(screen.getByText(/choisir « À la demande » ou attendre l’intégration requise/)).toBeInTheDocument();
  });

  it("locks the rules while the automation is active and offers pause", async () => {
    setRoutes([
      { path: "/api/automations/7", body: detail({ status: "active", approved_at: "2027-01-01T10:00:00Z", test_is_current: true, trigger: { mode: "on_demand" }, activation_blockers: [] }) },
      { path: "/api/catalog", body: CATALOG },
      { path: "/api/automations/7/runs", body: [] },
    ]);
    renderWithProviders(<AutomationPage />);
    expect(await screen.findByText("Mettez l’automatisation en pause pour modifier ses règles.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enregistrer les règles" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Mettre en pause" })).toBeInTheDocument();
    expect(screen.getByLabelText("Texte à traiter")).toBeInTheDocument();
  });
});

describe("Run history", () => {
  it("shows a retryable error instead of an empty history when runs fail to load", async () => {
    setRoutes([
      { path: "/api/automations/7", body: detail() },
      { path: "/api/catalog", body: CATALOG },
      { path: "/api/automations/7/runs", status: 500, body: {} },
    ]);
    renderWithProviders(<AutomationPage />);
    expect(await screen.findByText("Impossible de charger l’historique des exécutions pour le moment.")).toBeInTheDocument();
    expect(screen.queryByText("Aucune exécution pour l’instant.")).not.toBeInTheDocument();
  });
});

describe("Approvals", () => {
  const action = { id: 3, automation_id: 7, automation_name: "Devis export", run_id: 1, type: "send_email", payload: { label: "Envoyer la réponse", to: "achats@example.com", subject: "Votre devis", body: "Bonjour" }, status: "pending", execution: "not_executed", decided_at: null, created_at: null };

  it("approves an action and explains that nothing was sent without an integration", async () => {
    setRoutes([
      { path: "/api/actions?status=pending", body: [action] },
      { method: "POST", path: "/api/actions/3/approve", body: { ...action, status: "approved", execution: "manual_required" } },
    ]);
    renderWithProviders(<ApprovalsPage />);
    expect(await screen.findByText("Votre devis")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approuver" }));
    // An explicit confirmation is required: nothing is called before it.
    expect(calls("POST", "/api/actions/3/approve")).toHaveLength(0);
    expect(screen.getByText(/Elle ne sera pas exécutée automatiquement/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Oui, approuver" }));
    expect(await screen.findByText(/rien n’a été envoyé ni modifié/)).toBeInTheDocument();
    expect(calls("POST", "/api/actions/3/approve")).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Approuver" })).not.toBeInTheDocument();
  });

  it("shows a localized message when the action was already handled", async () => {
    setRoutes([
      { path: "/api/actions?status=pending", body: [action] },
      { method: "POST", path: "/api/actions/3/reject", status: 409, body: { detail: { code: "already_decided" } } },
    ]);
    renderWithProviders(<ApprovalsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Refuser" }));
    fireEvent.click(screen.getByRole("button", { name: "Oui, refuser" }));
    expect(await screen.findByText("Cette action a déjà été traitée.")).toBeInTheDocument();
  });

  it("shows an empty state", async () => {
    setRoutes([{ path: "/api/actions?status=pending", body: [] }]);
    renderWithProviders(<ApprovalsPage />);
    expect(await screen.findByText("Aucune action n’attend votre validation.")).toBeInTheDocument();
  });
});
