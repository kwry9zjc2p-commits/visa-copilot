import React from "react";
import { screen, fireEvent, waitFor, within } from "@testing-library/react";
import { SiteHeader } from "../components/SiteHeader";
import { renderWithProviders } from "./testUtils";

let pathname = "/";
jest.mock("next/navigation", () => ({ usePathname: () => pathname }));
jest.mock("next/link", () => ({ __esModule: true, default: ({ href, children, ...rest }: any) => <a href={href} {...rest}>{children}</a> }));
jest.mock("../lib/auth", () => ({ logout: jest.fn() }));
const { logout } = require("../lib/auth");

describe("SiteHeader", () => {
  beforeEach(() => { jest.clearAllMocks(); pathname = "/"; window.localStorage.clear(); });

  it("offers a skip link, concise desktop navigation, mobile navigation and logout", () => {
    renderWithProviders(<SiteHeader />);
    expect(screen.getByRole("link", { name: "Aller au contenu principal" })).toHaveAttribute("href", "#main-content");
    const desktop = screen.getByRole("navigation", { name: "Navigation principale" });
    const mobile = screen.getByRole("navigation", { name: "Navigation mobile" });
    expect(within(desktop).getByRole("link", { name: "Vue d’ensemble" })).toHaveAttribute("aria-current", "page");
    expect(within(desktop).getByRole("link", { name: "Automatisations" })).toHaveAttribute("href", "/automations");
    expect(within(desktop).getByRole("link", { name: "Dossiers" })).toHaveAttribute("href", "/dossiers");
    expect(within(desktop).getByRole("link", { name: "Validations" })).toHaveAttribute("href", "/approvals");
    expect(within(desktop).getByRole("link", { name: "Documents" })).toHaveAttribute("href", "/documents");
    expect(within(mobile).getAllByRole("link")).toHaveLength(5);
    expect(screen.getByRole("link", { name: "Historique" })).toHaveAttribute("href", "/activity");
    expect(screen.getByRole("link", { name: "Administration" })).toHaveAttribute("href", "/admin");
    expect(screen.getByRole("link", { name: /Copilote PME/ })).toHaveAttribute("href", "/");
    expect(screen.getByRole("button", { name: "Se déconnecter" })).toBeInTheDocument();
  });

  it("opens the secondary menu and closes it with Escape while restoring focus", () => {
    pathname = "/activity";
    renderWithProviders(<SiteHeader />);
    const summary = screen.getByText("Plus");
    const details = summary.closest("details");
    expect(details).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Historique" })).toHaveAttribute("aria-current", "page");
    fireEvent.click(summary);
    expect(details).toHaveAttribute("open");
    fireEvent.keyDown(details!, { key: "Escape" });
    expect(details).not.toHaveAttribute("open");
    expect(details?.querySelector("summary")).toHaveFocus();
  });

  it("hides session controls and navigation on the sign-in page", () => {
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
    expect(screen.getByRole("navigation", { name: "التنقل على الهاتف" })).toBeInTheDocument();
  });
});
