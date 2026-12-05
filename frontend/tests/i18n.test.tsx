import React from "react";
import { render, screen, act } from "@testing-library/react";
import "@testing-library/jest-dom";
import { LocaleProvider, useLocale } from "../context/LocaleContext";

function TestComponent(){
  const {t,setLocale,dir}=useLocale();
  return(<div>
    <span data-testid="dir">{dir}</span>
    <span data-testid="title">{t("home.title")}</span>
    <button onClick={()=>setLocale("ar")}>AR</button>
    <button onClick={()=>setLocale("en")}>EN</button>
  </div>);
}

describe("i18n",()=>{
  beforeEach(()=>{
    window.localStorage.clear();
  });
  it("defaults to French LTR",()=>{
    render(<LocaleProvider><TestComponent/></LocaleProvider>);
    expect(screen.getByTestId("dir")).toHaveTextContent("ltr");
    expect(screen.getByTestId("title")).toHaveTextContent("Préparez votre dossier");
    expect(document.documentElement.lang).toBe("fr");
    expect(document.documentElement.dir).toBe("ltr");
  });
  it("switches to Arabic RTL and persists",()=>{
    render(<LocaleProvider><TestComponent/></LocaleProvider>);
    act(()=>{screen.getByText("AR").click();});
    expect(screen.getByTestId("dir")).toHaveTextContent("rtl");
    expect(document.documentElement.lang).toBe("ar");
    expect(document.documentElement.dir).toBe("rtl");
    expect(window.localStorage.getItem("vc_locale")).toBe("ar");
  });
  it("switches to English LTR and persists",()=>{
    render(<LocaleProvider><TestComponent/></LocaleProvider>);
    act(()=>{screen.getByText("EN").click();});
    expect(screen.getByTestId("dir")).toHaveTextContent("ltr");
    expect(document.documentElement.lang).toBe("en");
    expect(document.documentElement.dir).toBe("ltr");
    expect(window.localStorage.getItem("vc_locale")).toBe("en");
  });
  it("restores persisted locale on reload",()=>{
    window.localStorage.setItem("vc_locale","ar");
    render(<LocaleProvider><TestComponent/></LocaleProvider>);
    expect(screen.getByTestId("dir")).toHaveTextContent("rtl");
    expect(screen.getByTestId("title")).toHaveTextContent("جهّز ملف تأشيرتك");
  });
});
