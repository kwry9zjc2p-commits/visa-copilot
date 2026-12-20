import React from "react";
import { screen, fireEvent, waitFor } from "@testing-library/react";
import Login from "../app/login/page";
import { renderWithProviders } from "./testUtils";

const replace = jest.fn();
const refresh = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ replace, refresh, push: jest.fn() }) }));
jest.mock("../lib/auth", () => ({ authenticate: jest.fn(), verifyMfaCode: jest.fn() }));
const { authenticate, verifyMfaCode } = require("../lib/auth");

function fill(email: string, password: string) {
  fireEvent.change(screen.getByLabelText("Adresse e-mail"), { target: { value: email } });
  fireEvent.change(screen.getByLabelText("Mot de passe"), { target: { value: password } });
}

describe("Login page", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    window.localStorage.clear();
    window.sessionStorage.clear();
  });

  it("validates fields and links errors to inputs", () => {
    renderWithProviders(<Login />);
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    const email = screen.getByLabelText("Adresse e-mail");
    expect(email).toHaveAttribute("aria-invalid", "true");
    expect(email).toHaveAttribute("aria-describedby", "email-error");
    expect(screen.getByText("Indiquez votre adresse e-mail.")).toBeInTheDocument();
    expect(email).toHaveFocus();
    expect(authenticate).not.toHaveBeenCalled();
  });

  it("enforces the password policy on registration before calling the API", () => {
    renderWithProviders(<Login />);
    fireEvent.click(screen.getByRole("button", { name: "Je crée un compte" }));
    expect(screen.getByRole("heading", { name: "Créer un compte" })).toBeInTheDocument();
    fill("personne@example.com", "faible");
    fireEvent.click(screen.getByRole("button", { name: "Créer mon compte" }));
    expect(screen.getByText("Choisissez un mot de passe de 15 à 128 caractères.")).toBeInTheDocument();
    expect(screen.getByLabelText("Mot de passe")).toHaveAttribute("aria-describedby", "password-error");
    expect(authenticate).not.toHaveBeenCalled();
  });

  it("keeps an overlong password intact and explains the registration limit", () => {
    renderWithProviders(<Login />);
    fireEvent.click(screen.getByRole("button", { name: "Je crée un compte" }));
    const password = "😀".repeat(129);
    fill("personne@example.com", password);
    expect(screen.getByLabelText("Mot de passe")).toHaveValue(password);
    fireEvent.click(screen.getByRole("button", { name: "Créer mon compte" }));
    expect(screen.getByText("Choisissez un mot de passe de 15 à 128 caractères.")).toBeInTheDocument();
    expect(authenticate).not.toHaveBeenCalled();
  });

  it("requires a business sector on registration and sends it", async () => {
    authenticate.mockResolvedValue({ kind: "ok" });
    renderWithProviders(<Login />);
    fireEvent.click(screen.getByRole("button", { name: "Je crée un compte" }));
    fill("personne@example.com", "phrase de passe sans composition");
    fireEvent.click(screen.getByRole("button", { name: "Créer mon compte" }));
    const sector = screen.getByLabelText("Votre activité");
    expect(screen.getByText("Choisissez votre activité.")).toBeInTheDocument();
    expect(sector).toHaveAttribute("aria-invalid", "true");
    expect(sector).toHaveFocus();
    expect(authenticate).not.toHaveBeenCalled();
    expect(screen.getByRole("option", { name: /Agence.*Bientôt disponible/ })).toBeInTheDocument();

    fireEvent.change(sector, { target: { value: "exporter" } });
    fireEvent.click(screen.getByRole("button", { name: "Créer mon compte" }));
    await waitFor(() => expect(authenticate).toHaveBeenCalledWith("register", "personne@example.com", "phrase de passe sans composition", "exporter"));
  });

  it("shows a clear message on wrong credentials (Enter submits the form)", async () => {
    authenticate.mockResolvedValue({ kind: "error", status: 401 });
    renderWithProviders(<Login />);
    fill("personne@example.com", "MauvaisMdp1");
    fireEvent.submit(screen.getByLabelText("Mot de passe").closest("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("Adresse e-mail ou mot de passe incorrect.");
    expect(replace).not.toHaveBeenCalled();
  });

  it("shows a network message when the server is unreachable", async () => {
    authenticate.mockRejectedValue(new TypeError("Failed to fetch"));
    renderWithProviders(<Login />);
    fill("personne@example.com", "BonMotDePasse1");
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Le serveur est injoignable");
    expect(alert).not.toHaveTextContent("Failed to fetch");
  });

  it("handles the MFA step: format check, invalid code, back, success", async () => {
    authenticate.mockResolvedValue({ kind: "mfa" });
    renderWithProviders(<Login />);
    fill("personne@example.com", "BonMotDePasse1");
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await screen.findByRole("heading", { name: "Vérification en deux étapes" })).toBeInTheDocument();
    const code = screen.getByLabelText("Code à 6 chiffres");
    await waitFor(() => expect(code).toHaveFocus());

    fireEvent.change(code, { target: { value: "12a" } });
    expect(code).toHaveValue("12");
    fireEvent.click(screen.getByRole("button", { name: "Vérifier le code" }));
    expect(screen.getByText("Le code doit contenir exactement 6 chiffres.")).toBeInTheDocument();
    expect(verifyMfaCode).not.toHaveBeenCalled();

    verifyMfaCode.mockResolvedValueOnce({ ok: false, status: 401 });
    fireEvent.change(code, { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Vérifier le code" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Code invalide ou expiré");

    verifyMfaCode.mockResolvedValueOnce({ ok: true, status: 200 });
    fireEvent.change(code, { target: { value: "654321" } });
    fireEvent.click(screen.getByRole("button", { name: "Vérifier le code" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
    expect(verifyMfaCode).toHaveBeenLastCalledWith("personne@example.com", "654321");
  });

  it("can go back from MFA to the credentials form", async () => {
    authenticate.mockResolvedValue({ kind: "mfa" });
    renderWithProviders(<Login />);
    fill("personne@example.com", "BonMotDePasse1");
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    fireEvent.click(await screen.findByRole("button", { name: "Revenir à la connexion" }));
    expect(screen.getByLabelText("Mot de passe")).toHaveValue("");
  });

  it("never writes credentials to web storage", async () => {
    const setItem = jest.spyOn(Storage.prototype, "setItem");
    authenticate.mockResolvedValue({ kind: "ok" });
    renderWithProviders(<Login />);
    fill("personne@example.com", "BonMotDePasse1");
    fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
    for (const [, value] of setItem.mock.calls) expect(String(value)).not.toContain("BonMotDePasse1");
    expect(JSON.stringify({ ...window.localStorage, ...window.sessionStorage })).not.toContain("BonMotDePasse1");
    setItem.mockRestore();
  });

  it("toggles password visibility accessibly", () => {
    renderWithProviders(<Login />);
    const input = screen.getByLabelText("Mot de passe");
    expect(input).toHaveAttribute("type", "password");
    fireEvent.click(screen.getByRole("button", { name: "Afficher le mot de passe" }));
    expect(input).toHaveAttribute("type", "text");
    expect(screen.getByRole("button", { name: "Masquer le mot de passe" })).toHaveAttribute("aria-pressed", "true");
  });
});
