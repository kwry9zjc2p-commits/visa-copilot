import React from "react";
import { render, screen, act, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom";
import { LocaleProvider } from "../context/LocaleContext";
import { Checklist } from "../components/Checklist";
import { FileUpload } from "../components/FileUpload";

// Mock authedFetch
jest.mock("../lib/auth",()=>({
  authedFetch:jest.fn()
}));
const {authedFetch}=require("../lib/auth");

describe("Checklist states",()=>{
  it("shows loading",()=>{
    authedFetch.mockImplementation(()=>new Promise(()=>{}));
    render(<LocaleProvider><Checklist applicationId={1}/></LocaleProvider>);
    expect(screen.getByText("Chargement...")).toBeInTheDocument();
  });
  it("shows empty state",async()=>{
    authedFetch.mockResolvedValue({ok:true,json:async()=>({requirements:[]})});
    render(<LocaleProvider><Checklist applicationId={1}/></LocaleProvider>);
    await waitFor(()=>expect(screen.getByText("Aucune exigence disponible")).toBeInTheDocument());
  });
  it("shows error state",async()=>{
    authedFetch.mockRejectedValue(new Error("fail"));
    render(<LocaleProvider><Checklist applicationId={1}/></LocaleProvider>);
    await waitFor(()=>expect(screen.getByText("Erreur API")).toBeInTheDocument());
  });
  it("shows requirements with status",async()=>{
    authedFetch.mockResolvedValue({ok:true,json:async()=>({requirements:[{id:1,label:"Passeport",status:"ok",source_id:1}]})});
    render(<LocaleProvider><Checklist applicationId={1}/></LocaleProvider>);
    await waitFor(()=>expect(screen.getByText("Passeport")).toBeInTheDocument());
    expect(screen.getByText("À jour")).toBeInTheDocument();
  });
});

describe("FileUpload states",()=>{
  it("shows consent warning",()=>{
    render(<LocaleProvider><FileUpload/></LocaleProvider>);
    expect(screen.getByText(/données sensibles/)).toBeInTheDocument();
  });
  it("shows format error",()=>{
    render(<LocaleProvider><FileUpload/></LocaleProvider>);
    const input=screen.getByRole("textbox") as HTMLInputElement;
    // Simulate invalid file
    const file=new File(["fake"],"test.exe",{type:"application/octet-stream"});
    Object.defineProperty(input,"files",{value:[file]});
    act(()=>{input.dispatchEvent(new Event("change"));});
    expect(screen.getByText(/Format non accepté/)).toBeInTheDocument();
  });
});
