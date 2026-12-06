import React from "react";
import { screen, fireEvent, waitFor } from "@testing-library/react";
import { DocumentLibrary } from "../components/DocumentLibrary";
import { renderWithProviders, jsonResponse } from "./testUtils";

jest.mock("../lib/auth", () => ({ authedFetch: jest.fn() }));
const { authedFetch } = require("../lib/auth");

const sample = [
  { id: "a1", filename: "exemple-fictif.pdf", mime_type: "application/pdf", size: 2048 },
  { id: "b2", filename: "photo-test.png", mime_type: "image/png", size: 3 * 1024 * 1024 },
];

describe("DocumentLibrary", () => {
  beforeEach(() => jest.clearAllMocks());

  it("shows loading then the empty state", async () => {
    authedFetch.mockResolvedValue(jsonResponse(200, []));
    renderWithProviders(<DocumentLibrary />);
    expect(screen.getByRole("status")).toHaveTextContent("Chargement de vos documents");
    expect(await screen.findByText(/aucun document/)).toBeInTheDocument();
  });

  it("shows a friendly error and retries", async () => {
    authedFetch.mockResolvedValueOnce(jsonResponse(500, { detail: "sqlalchemy.exc.OperationalError" }));
    renderWithProviders(<DocumentLibrary />);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Impossible de charger vos documents");
    expect(alert).not.toHaveTextContent(/sqlalchemy/);
    authedFetch.mockResolvedValueOnce(jsonResponse(200, sample));
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByText("exemple-fictif.pdf")).toBeInTheDocument();
  });

  it("lists documents with type and size", async () => {
    authedFetch.mockResolvedValue(jsonResponse(200, sample));
    renderWithProviders(<DocumentLibrary />);
    expect(await screen.findByText("exemple-fictif.pdf")).toBeInTheDocument();
    expect(screen.getByText("photo-test.png")).toBeInTheDocument();
    expect(screen.getByText(/PNG · 3/)).toBeInTheDocument();
  });

  it("asks for confirmation, can be cancelled, then deletes", async () => {
    authedFetch.mockResolvedValueOnce(jsonResponse(200, sample));
    renderWithProviders(<DocumentLibrary />);
    fireEvent.click(await screen.findByRole("button", { name: "Supprimer exemple-fictif.pdf" }));
    expect(screen.getByText(/Supprimer définitivement « exemple-fictif.pdf »/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Supprimer définitivement" })).toHaveFocus();

    fireEvent.click(screen.getByRole("button", { name: "Annuler" }));
    expect(screen.queryByRole("button", { name: "Supprimer définitivement" })).not.toBeInTheDocument();
    expect(authedFetch).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Supprimer exemple-fictif.pdf" }));
    authedFetch.mockResolvedValueOnce(jsonResponse(200, { message: "Document supprimé" }));
    fireEvent.click(screen.getByRole("button", { name: "Supprimer définitivement" }));
    await waitFor(() => expect(screen.queryByText("exemple-fictif.pdf")).not.toBeInTheDocument());
    expect(authedFetch).toHaveBeenLastCalledWith(expect.stringContaining("/api/documents/a1"), { method: "DELETE" });
    expect(screen.getByText("Document supprimé")).toBeInTheDocument();
    expect(screen.getByText("photo-test.png")).toBeInTheDocument();
  });

  it("keeps the document and explains when deletion fails", async () => {
    authedFetch.mockResolvedValueOnce(jsonResponse(200, sample));
    renderWithProviders(<DocumentLibrary />);
    fireEvent.click(await screen.findByRole("button", { name: "Supprimer photo-test.png" }));
    authedFetch.mockResolvedValueOnce(jsonResponse(500, { detail: "OSError: [Errno 13]" }));
    fireEvent.click(screen.getByRole("button", { name: "Supprimer définitivement" }));
    const alert = await screen.findByText(/La suppression a échoué/);
    expect(alert).toBeInTheDocument();
    expect(screen.queryByText(/Errno/)).not.toBeInTheDocument();
    expect(screen.getByText("photo-test.png")).toBeInTheDocument();
  });
});
