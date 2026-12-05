"use client";
import { useState, useEffect } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { Loader } from "./Loader";
type Requirement={
  id:number;
  label:string;
  status:"ok"|"a_confirmer";
  source_id:number;
  source?:{title:string;url:string;consulted_at:string;verification_status:string};
};
export function Checklist({applicationId,destination,visaType}:{applicationId:number;destination:string;visaType:string}){
  const [data,setData]=useState<any>(null);
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(true);
  useEffect(()=>{
    authedFetch(`${API_URL}/api/visas/checklist?application_id=${applicationId}`)
      .then(r=>r.ok?r.json():Promise.reject())
      .then(setData)
      .catch(()=>setError("Erreur API"))
      .finally(()=>setLoading(false));
  },[applicationId,destination,visaType]);
  if(loading) return <Loader/>;
  if(error) return <div className="alert-warning">{error}</div>;
  if(!data) return null;
  if(data.status==="unsupported_combination") return <div className="card"><p>Combinaison non prise en charge. Consultez une source officielle.</p></div>;
  if(!data.requirements||data.requirements.length===0) return <div className="card"><p>Aucune exigence disponible.</p></div>;
  return(<div className="card space-y-4">
    <h2 className="text-xl font-bold">Checklist des documents</h2>
    {data.requirements.map((r:Requirement)=>(<div key={r.id} className="border rounded p-3 space-y-1">
      <div className="flex justify-between items-center">
        <span className="font-medium">{r.label}</span>
        <span className={`text-sm px-2 py-1 rounded ${r.status==="ok"?"bg-success-light text-success":"bg-warning-light text-warning"}`}>
          {r.status==="ok"?"À jour":"À confirmer"}
        </span>
      </div>
      <p className="text-sm text-gray-600">Vérifiez que ce document est valide et à jour.</p>
      {r.source && (<div className="text-xs text-gray-500">
        Source : <a href={r.source.url} target="_blank" rel="noopener noreferrer" className="underline">{r.source.title}</a>
        {" — "}Dernière vérification : {r.source.consulted_at}
      </div>)}
      {!r.source && <div className="text-xs text-warning">Source indisponible</div>}
    </div>))}
    <p className="text-xs text-gray-500">{data.disclaimer}</p>
  </div>);
}
