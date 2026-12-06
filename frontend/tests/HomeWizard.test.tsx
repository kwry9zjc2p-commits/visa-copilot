import React from "react";
import { screen, fireEvent, waitFor } from "@testing-library/react";
import Home from "../app/page";
import { renderWithProviders, jsonResponse } from "./testUtils";

jest.mock("../lib/auth", () => ({ authedFetch: jest.fn() }));
const { authedFetch } = require("../lib/auth");

function routeFetch(createStatus: number) {
  authedFetch.mockImplementation(async (url: string, options?: RequestInit) => {
    if (url.includes("/api/documents/")) return jsonResponse(200, []);
    if (url.includes("/api/visas/checklist")) return jsonResponse(200, { status: "unsupported_combination", requirements: [] });
    if (url.includes("/api/visas/") && options?.method === "POST") return jsonResponse(createStatus, createStatus === 200 ? { id: 7 } : { detail: "Internal error" });
    return jsonResponse(404, {});
  });
}

function fillAll() {
  fireEvent.change(screen.getByLabelText("Pays de destination"), { target: { value: "France" } });
  fireEvent.click(screen.getByRole("button", { name: "Suivant" }));
  fireEvent.change(screen.getByLabelText("Motif du séjour"), { target: { value: "tourisme" } });
  fireEvent.change(screen.getByLabelText("Durée prévue"), { target: { value: "10 jours" } });
  fireEvent.click(screen.getByRole("button", { name: "Suivant" }));
  fireEvent.change(screen.getByLabelText("Nationalité"), { target: { value: "tunisienne" } });
  fireEvent.change(screen.getByLabelText("Pays de résidence"), { target: { value: "Tunisie" } });
  fireEvent.click(screen.getByRole("button", { name: "Suivant" }));
}

describe("Home wizard", () => {
  beforeEach(() => { jest.clearAllMocks(); window.localStorage.clear(); });

  it("keeps the no-guarantee disclaimer visible", async () => {
    routeFetch(200);
    renderWithProviders(<Home />);
    await screen.findByText(/aucun document/);
    expect(screen.getByText("Visa Copilot ne garantit pas l’obtention d’un visa.")).toBeInTheDocument();
  });

  it("blocks the step, focuses and describes the empty field", async () => {
    routeFetch(200);
    renderWithProviders(<Home />);
    await screen.findByText(/aucun document/);
    fireEvent.click(screen.getByRole("button", { name: "Suivant" }));
    const input = screen.getByLabelText("Pays de destination");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAttribute("aria-describedby", "destination-error");
    expect(input).toHaveFocus();
    expect(screen.getByText("Indiquez le pays de destination.")).toBeInTheDocument();
  });

  it("marks the current step for assistive technologies", async () => {
    routeFetch(200);
    renderWithProviders(<Home />);
    await screen.findByText(/aucun document/);
    const current = screen.getByRole("list", { name: "Étapes de création du dossier" }).querySelector('[aria-current="step"]');
    expect(current).toHaveTextContent("Destination");
  });

  it("shows an inline, non-technical error when creation fails", async () => {
    routeFetch(500);
    renderWithProviders(<Home />);
    await screen.findByText(/aucun document/);
    fillAll();
    expect(screen.getByText("France")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirmer et créer le dossier" }));
    const alert = await screen.findByText(/Impossible de créer le dossier/);
    expect(alert).toBeInTheDocument();
    expect(screen.queryByText("Internal error")).not.toBeInTheDocument();
  });

  it("lets the user edit a value from the summary", async () => {
    routeFetch(200);
    renderWithProviders(<Home />);
    await screen.findByText(/aucun document/);
    fillAll();
    fireEvent.click(screen.getByRole("button", { name: /Modifier — Durée prévue/ }));
    expect(screen.getByLabelText("Durée prévue")).toHaveValue("10 jours");
  });

  it("creates the application, then shows checklist, upload and library", async () => {
    routeFetch(200);
    renderWithProviders(<Home />);
    await screen.findByText(/aucun document/);
    fillAll();
    fireEvent.click(screen.getByRole("button", { name: "Confirmer et créer le dossier" }));
    expect(await screen.findByRole("heading", { name: "Dossier créé" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Checklist des documents" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Ajouter un document" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText(/aucun document/)).toBeInTheDocument());
  });
});
