import React from "react";
import { screen, fireEvent, waitFor } from "@testing-library/react";
import { SiteHeader } from "../components/SiteHeader";
import { renderWithProviders } from "./testUtils";

let pathname = "/";
jest.mock("next/navigation", () => ({ usePathname: () => pathname }));
jest.mock("next/link", () => ({ __esModule: true, default: ({ href, children, ...rest }: any) => <a href={href} {...rest}>{children}</a> }));
jest.mock("../lib/auth", () => ({ logout: jest.fn() }));
const { logout } = require("../lib/auth");

describe("SiteHeader", () => {
  beforeEach(() => { jest.clearAllMocks(); pathname = "/"; window.localStorage.clear(); });

  it("offers a skip link, navigation and a logout control", () => {
    renderWithProviders(<SiteHeader />);
    expect(screen.getByRole("link", { name: "Aller au contenu principal" })).toHaveAttribute("href", "#main-content");
    expect(screen.getByRole("link", { name: "Automatisations" })).toHaveAttribute("aria-current", "page");
    for (const [name, href] of [["Validations", "/approvals"], ["Historique", "/activity"], ["Documents", "/documents"]]) {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", href);
    }
    expect(screen.getByRole("link", { name: /Copilote PME/ })).toHaveAttribute("href", "/");
    expect(screen.getByRole("button", { name: "Se déconnecter" })).toBeInTheDocument();
  });

  it("hides session controls on the sign-in page", () => {
    pathname = "/login";
    renderWithProviders(<SiteHeader />);
    expect(screen.queryByRole("button", { name: "Se déconnecter" })).not.toBeInTheDocument();
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Langue de l’interface")).toBeInTheDocument();
  });

  it("shows a localized error and stays when logout fails", async () => {
    logout.mockResolvedValue(false);
    renderWithProviders(<SiteHeader />);
    fireEvent.click(screen.getByRole("button", { name: "Se déconnecter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("La déconnexion a échoué");
    await waitFor(() => expect(screen.getByRole("button", { name: "Se déconnecter" })).not.toBeDisabled());
  });

  it("switches the interface to Arabic RTL", () => {
    renderWithProviders(<SiteHeader />);
    fireEvent.change(screen.getByLabelText("Langue de l’interface"), { target: { value: "ar" } });
    expect(document.documentElement.dir).toBe("rtl");
    expect(screen.getByRole("button", { name: "تسجيل الخروج" })).toBeInTheDocument();
  });
});
