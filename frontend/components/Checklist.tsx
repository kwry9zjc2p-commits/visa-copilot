"use client";
import { useState, useEffect } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { Loader } from "./Loader";
import { useLocale } from "../context/LocaleContext";
type Requirement={
  id:number;
  label:string;
  status:"ok"|"a_confirmer";
  source_id:number;
  source?:{title:string;url:string;consulted_at:string;verification_status:string};
};
export function Checklist({applicationId,destination,visaType}:{applicationId:number;destination:string;visaType:string}){
  const [data,setData]=useState<any>(null);
  const [error,setError]=useState(false);
  const [loading,setLoading]=useState(true);
  const {t}=useLocale();
  useEffect(()=>{
    authedFetch(`${API_URL}/api/visas/checklist?application_id=${applicationId}`)
      .then(r=>r.ok?r.json():Promise.reject())
      .then(setData)
      .catch(()=>setError(true))
      .finally(()=>setLoading(false));
  },[applicationId,destination,visaType]);
  if(loading) return <div aria-live="polite" aria-busy="true"><Loader/></div>;
  if(error) return <div className="alert-warning" role="alert">{t("checklist.error")}</div>;
  if(!data) return null;
  if(data.status==="unsupported_combination") return <div className="card"><p>{t("checklist.unsupported")}</p></div>;
  if(!data.requirements||data.requirements.length===0) return <div className="card"><p>{t("checklist.empty")}</p></div>;
  return(<div className="card space-y-4">
    <h2 className="text-xl font-bold">{t("checklist.title")}</h2>
    {data.requirements.map((r:Requirement)=>(<div key={r.id} className="space-y-2 rounded-xl border border-slate-200 p-4">
      <div className="flex justify-between items-center">
        <span className="font-medium">{r.label}</span>
        <span className={`text-sm px-2 py-1 rounded ${r.status==="ok"?"bg-success-light text-success":"bg-warning-light text-warning"}`}>
          {r.status==="ok"?t("checklist.ok"):t("checklist.review")}
        </span>
      </div>
      <p className="text-sm text-slate-600">{t("checklist.documentGuidance")}</p>
      {r.source && (<div className="text-xs text-gray-500">
        {t("checklist.source.label")} <a href={r.source.url} target="_blank" rel="noopener noreferrer" className="font-medium text-blue-700 underline underline-offset-2">{r.source.title}</a>
        {" — "}{t("checklist.checked")} {r.source.consulted_at}
      </div>)}
      {!r.source && <div className="text-xs font-medium text-warning">{t("checklist.source.unavailable")}</div>}
    </div>))}
    <p className="rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-600">{t("checklist.disclaimer")}</p>
  </div>);
}
