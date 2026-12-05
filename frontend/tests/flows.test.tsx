import React from "react";
import { render, screen, act, waitFor, fireEvent } from "@testing-library/react";
import { LocaleProvider } from "../context/LocaleContext";
import { ToastProvider } from "../context/ToastContext";
import { Checklist } from "../components/Checklist";
import { FileUpload } from "../components/FileUpload";

jest.mock("../lib/auth", () => ({
  authedFetch: jest.fn(),
}));
const { authedFetch } = require("../lib/auth");

function renderWithProviders(element: React.ReactNode) {
  return render(
    <LocaleProvider>
      <ToastProvider>{element}</ToastProvider>
    </LocaleProvider>,
  );
}

describe("Checklist states", () => {
  beforeEach(() => jest.clearAllMocks());

  it("shows loading", () => {
    authedFetch.mockImplementation(() => new Promise(() => {}));
    renderWithProviders(<Checklist applicationId={1} destination="France" visaType="short_stay" />);
    expect(screen.getByText("Chargement...")).toBeInTheDocument();
  });

  it("shows empty state", async () => {
    authedFetch.mockResolvedValue({ ok: true, json: async () => ({ requirements: [] }) });
    renderWithProviders(<Checklist applicationId={1} destination="France" visaType="short_stay" />);
    await waitFor(() => expect(screen.getByText(/Aucune exigence disponible/)).toBeInTheDocument());
  });

  it("shows error state", async () => {
    authedFetch.mockRejectedValue(new Error("fail"));
    renderWithProviders(<Checklist applicationId={1} destination="France" visaType="short_stay" />);
    await waitFor(() => expect(screen.getByText("Erreur API")).toBeInTheDocument());
  });

  it("shows requirements with status", async () => {
    authedFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ requirements: [{ id: 1, label: "Passeport", status: "ok", source_id: 1 }] }),
    });
    renderWithProviders(<Checklist applicationId={1} destination="France" visaType="short_stay" />);
    await waitFor(() => expect(screen.getByText("Passeport")).toBeInTheDocument());
    expect(screen.getByText("À jour")).toBeInTheDocument();
  });
});

describe("FileUpload states", () => {
  it("shows the backend storage warning", () => {
    renderWithProviders(<FileUpload />);
    expect(screen.getByText(/envoyés au backend/)).toBeInTheDocument();
  });

  it("shows a format error for unsupported files", () => {
    renderWithProviders(<FileUpload />);
    const input = screen.getByLabelText("Choisir un document à importer") as HTMLInputElement;
    const file = new File(["fake"], "test.exe", { type: "application/octet-stream" });
    fireEvent.change(input, { target: { files: [file] } });
    expect(screen.getByText(/Format non accepté/)).toBeInTheDocument();
  });
});
