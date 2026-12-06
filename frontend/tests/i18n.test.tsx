import React from "react";
import { render, screen, act } from "@testing-library/react";
import "@testing-library/jest-dom";
import { LocaleProvider, useLocale } from "../context/LocaleContext";
import { messages, t, locales } from "../lib/i18n";
import { errorKeyForResult, errorKeyForStatus } from "../lib/errors";
import { uploadErrorKey, analysisErrorKey } from "../components/FileUpload";

function TestComponent(){
  const {t,setLocale,dir}=useLocale();
  return(<div>
    <span data-testid="dir">{dir}</span>
    <span data-testid="title">{t("dashboard.title")}</span>
    <button onClick={()=>setLocale("ar")}>AR</button>
    <button onClick={()=>setLocale("en")}>EN</button>
  </div>);
}

describe("i18n",()=>{
  beforeEach(()=>{ window.localStorage.clear(); });
  it("defaults to French LTR",()=>{
    render(<LocaleProvider><TestComponent/></LocaleProvider>);
    expect(screen.getByTestId("dir")).toHaveTextContent("ltr");
    expect(screen.getByTestId("title")).toHaveTextContent("Vos automatisations");
    expect(document.documentElement.lang).toBe("fr");
    expect(document.documentElement.dir).toBe("ltr");
  });
  it("switches to Arabic RTL and persists only the locale",()=>{
    render(<LocaleProvider><TestComponent/></LocaleProvider>);
    act(()=>{screen.getByText("AR").click();});
    expect(screen.getByTestId("dir")).toHaveTextContent("rtl");
    expect(document.documentElement.lang).toBe("ar");
    expect(document.documentElement.dir).toBe("rtl");
    expect(window.localStorage.getItem("vc_locale")).toBe("ar");
    expect(Object.keys(window.localStorage)).toEqual(["vc_locale"]);
  });
  it("switches to English LTR and persists",()=>{
    render(<LocaleProvider><TestComponent/></LocaleProvider>);
    act(()=>{screen.getByText("EN").click();});
    expect(screen.getByTestId("dir")).toHaveTextContent("ltr");
    expect(document.documentElement.lang).toBe("en");
    expect(window.localStorage.getItem("vc_locale")).toBe("en");
  });
  it("restores persisted locale on reload",()=>{
    window.localStorage.setItem("vc_locale","ar");
    render(<LocaleProvider><TestComponent/></LocaleProvider>);
    expect(screen.getByTestId("dir")).toHaveTextContent("rtl");
    expect(screen.getByTestId("title")).toHaveTextContent("عمليات الأتمتة الخاصة بك");
  });
  it("ignores an unknown persisted locale",()=>{
    window.localStorage.setItem("vc_locale","xx");
    render(<LocaleProvider><TestComponent/></LocaleProvider>);
    expect(screen.getByTestId("dir")).toHaveTextContent("ltr");
  });
});

describe("dictionaries",()=>{
  const frKeys = Object.keys(messages.fr).sort();
  it.each(locales)("%s has exactly the same non-empty keys as French",(locale)=>{
    expect(Object.keys(messages[locale]).sort()).toEqual(frKeys);
    for (const value of Object.values(messages[locale])) expect(value.trim()).not.toBe("");
  });
  it.each(locales)("%s keeps placeholders consistent",(locale)=>{
    for (const key of frKeys) {
      const expected = (messages.fr as Record<string,string>)[key].match(/\{\w+\}/g)?.sort() ?? [];
      const actual = (messages[locale] as Record<string,string>)[key].match(/\{\w+\}/g)?.sort() ?? [];
      expect([key, actual]).toEqual([key, expected]);
    }
  });
  it.each(locales)("%s never promises approval or eligibility",(locale)=>{
    const forbidden = [/vous serez accepté/i, /visa garanti/i, /garantie d’obtention(?! de visa\.)/i, /you will be approved/i, /guaranteed approval/i, /admissible/i, /eligible\b/i, /سيتم قبول/];
    for (const value of Object.values(messages[locale])) for (const pattern of forbidden) expect(value).not.toMatch(pattern);
  });
  it.each(locales)("%s never presents the product as a lawyer or as fully autonomous",(locale)=>{
    const forbidden = [/remplace(r)? (l’|l')avocat/i, /replaces? (a|your) lawyer/i, /يعوّض المحامي/, /envoi(e)? automatiquement/i, /sends? automatically/i, /conseil juridique personnalisé/i];
    for (const value of Object.values(messages[locale])) for (const pattern of forbidden) expect(value).not.toMatch(pattern);
  });
  it("interpolates variables and falls back to the key",()=>{
    expect(t("fr","dashboard.pending.count",{count:3})).toBe("Actions en attente de votre validation : 3");
    expect(t("en","dashboard.kill.done",{count:2})).toMatch(/2/);
    expect(t("fr","unknown.key")).toBe("unknown.key");
  });
});

describe("error mapping",()=>{
  it("maps statuses to user-facing keys",()=>{
    expect(errorKeyForStatus(0)).toBe("errors.network");
    expect(errorKeyForStatus(401)).toBe("errors.session");
    expect(errorKeyForStatus(429)).toBe("errors.tooMany");
    expect(errorKeyForStatus(502)).toBe("errors.server");
    expect(uploadErrorKey(413)).toBe("upload.error.size");
    expect(uploadErrorKey(400)).toBe("upload.error.rejected");
    expect(analysisErrorKey(503)).toBe("upload.error.ocrUnavailable");
    expect(analysisErrorKey(422)).toBe("upload.error.unreadable");
    expect(errorKeyForResult({ status: 409, code: "integration_required" })).toBe("errors.code.integration_required");
    expect(errorKeyForResult({ status: 409, code: "something_unknown" })).toBe("errors.generic");
    expect(errorKeyForResult({ status: 0 })).toBe("errors.network");
  });
});
