import React from "react";
import { screen, waitFor, fireEvent, act } from "@testing-library/react";
import { FileUpload } from "../components/FileUpload";
import { renderWithProviders, jsonResponse, FakeXHR } from "./testUtils";

jest.mock("../lib/auth", () => ({ authedFetch: jest.fn() }));
const { authedFetch } = require("../lib/auth");

describe("FileUpload states", () => {
  const OriginalXHR = window.XMLHttpRequest;
  beforeEach(() => {
    jest.clearAllMocks();
    FakeXHR.instances = [];
    (window as unknown as { XMLHttpRequest: unknown }).XMLHttpRequest = FakeXHR;
  });
  afterAll(() => { window.XMLHttpRequest = OriginalXHR; });

  function choose(name = "scan.pdf", content = "%PDF-fake") {
    const input = screen.getByLabelText("Choisir un document à importer") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File([content], name, { type: "application/pdf" })] } });
  }

  it("shows the backend storage warning", () => {
    renderWithProviders(<FileUpload />);
    expect(screen.getByText(/envoyés au serveur/)).toBeInTheDocument();
  });

  it("shows a format error linked to the file input", () => {
    renderWithProviders(<FileUpload />);
    choose("test.exe");
    expect(screen.getByRole("alert")).toHaveTextContent(/Format non accepté/);
    expect(screen.getByLabelText("Choisir un document à importer")).toHaveAttribute("aria-describedby", expect.stringContaining("upload-error"));
  });

  it("requires explicit consent before sending anything", () => {
    renderWithProviders(<FileUpload />);
    choose();
    fireEvent.click(screen.getByRole("button", { name: "Importer le document" }));
    expect(screen.getByText(/Cochez la case de consentement/)).toBeInTheDocument();
    expect(screen.getByRole("checkbox")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("checkbox")).toHaveFocus();
    expect(FakeXHR.instances).toHaveLength(0);
  });

  it("never shows the raw backend detail when the upload is rejected", async () => {
    FakeXHR.next = { status: 400, body: JSON.stringify({ detail: "Type MIME non autorisé (libmagic: application/x-dosexec)" }) };
    renderWithProviders(<FileUpload />);
    choose();
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Importer le document" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/Ce fichier a été refusé/);
    expect(alert).not.toHaveTextContent(/libmagic|MIME/);
    expect(FakeXHR.instances[0].withCredentials).toBe(true);
  });

  it("uploads, reports the id and maps an OCR outage to a friendly message", async () => {
    FakeXHR.next = { status: 200, body: JSON.stringify({ id: "doc-1" }) };
    authedFetch.mockResolvedValue(jsonResponse(503, { detail: "TesseractNotFoundError: /usr/bin/tesseract" }));
    const onUploaded = jest.fn();
    renderWithProviders(<FileUpload onUploaded={onUploaded} />);
    choose();
    fireEvent.click(screen.getByRole("checkbox"));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Importer le document" })); });
    await waitFor(() => expect(onUploaded).toHaveBeenCalledWith("doc-1"));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/analyse automatique est indisponible/);
    expect(alert).not.toHaveTextContent(/Tesseract/);
  });

  it("shows analysed fields with localized names and review flags", async () => {
    FakeXHR.next = { status: 200, body: JSON.stringify({ id: "doc-2" }) };
    authedFetch.mockResolvedValue(jsonResponse(200, {
      fields: [{ field: "date_expiration", value: "01/01/2030", needs_review: false }, { field: "montant", value: null, needs_review: true }],
      unread_fields: ["montant"],
      disclaimer: "x",
    }));
    renderWithProviders(<FileUpload />);
    choose();
    fireEvent.click(screen.getByRole("checkbox"));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Importer le document" })); });
    expect(await screen.findByText("Date d’expiration")).toBeInTheDocument();
    expect(screen.getByText("À vérifier")).toBeInTheDocument();
    expect(screen.getByText(/Champs non lus/)).toHaveTextContent("Montant");
    expect(screen.getByText(/Extraction automatique indicative/)).toBeInTheDocument();
  });
});
