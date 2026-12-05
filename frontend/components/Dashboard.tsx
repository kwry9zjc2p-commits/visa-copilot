"use client";
import { useState, useEffect } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
export function Dashboard({applicationId}:{applicationId:number}){
  const [data,setData]=useState<any>(null);
  useEffect(()=>{ authedFetch(`${API_URL}/api/dashboard/${applicationId}`).then(r=>r.json()).then(setData); },[applicationId]);
  if(!data) return null;
  const statusColor:Record<string,string>={"pending":"bg-gray-400","uploaded":"bg-blue-500","awaiting_review":"bg-yellow-500","ready":"bg-green-600"};
  return(<div className="space-y-4">
    <h2 className="text-xl font-bold">Suivi du dossier</h2>
    <div className="space-y-2">
      {data.timeline.map((t:any,i:number)=>(<div key={i} className="flex items-center gap-3">
        <div className={`w-3 h-3 rounded-full ${statusColor[t.status]}`}></div>
        <span className="flex-1">{t.label}</span>
        <span className="text-sm text-gray-600">{t.status}{t.confirmed_by_user?" (confirmé par vous)":""}</span>
        {t.due_date && <span className="text-sm text-red-600">Échéance : {t.due_date}</span>}
      </div>))}
    </div>
    <div><h3 className="font-semibold">Tâches restantes</h3><ul className="list-disc pl-5">{data.remaining_tasks.map((t:string,i:number)=><li key={i}>{t}</li>)}</ul></div>
    <div><h3 className="font-semibold">Dates importantes</h3><ul className="list-disc pl-5">{data.important_dates.map((d:any,i:number)=><li key={i}>{d.label} : {d.date}</li>)}</ul></div>
    <p className="text-xs text-gray-500">{data.disclaimer}</p>
  </div>);
}
