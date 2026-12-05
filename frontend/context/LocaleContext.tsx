"use client";
import { createContext, useContext, useState, useEffect, ReactNode } from "react";
import { Locale, defaultLocale, t as translate, getDir, locales } from "../lib/i18n";
type LocaleContextType={locale:Locale,setLocale:(l:Locale)=>void,t:(key:string)=>string,dir:"ltr"|"rtl"};
const LocaleContext=createContext<LocaleContextType|undefined>(undefined);
const STORAGE_KEY="vc_locale";
export function LocaleProvider({children}:{children:ReactNode}){
  const [locale,setLocaleState]=useState<Locale>(defaultLocale);
  useEffect(()=>{
    try {
      const stored=window.localStorage.getItem(STORAGE_KEY);
      if(stored && locales.includes(stored as Locale)) setLocaleState(stored as Locale);
    } catch { /* Le choix par défaut reste utilisable si le stockage est désactivé. */ }
  },[]);
  useEffect(()=>{
    document.documentElement.lang=locale;
    document.documentElement.dir=getDir(locale);
  },[locale]);
  const setLocale=(l:Locale)=>{
    setLocaleState(l);
    try { window.localStorage.setItem(STORAGE_KEY,l); } catch { /* Le changement reste actif pour cette session. */ }
  };
  const value={locale,setLocale,t:(key:string)=>translate(locale,key),dir:getDir(locale)};
  return(<LocaleContext.Provider value={value}>
    <div dir={value.dir}>{children}</div>
  </LocaleContext.Provider>);
}
export function useLocale(){
  const ctx=useContext(LocaleContext);
  if(!ctx) throw new Error("useLocale must be used within LocaleProvider");
  return ctx;
}
