"use client";
import { useState, useEffect, useCallback } from "react";
import { authedFetch } from "../../../lib/auth";
import { API_URL } from "../../../lib/api";
import { useToast } from "../../../context/ToastContext";
import { useLocale } from "../../../context/LocaleContext";
import { Loader } from "../../../components/Loader";
type Source={id:number;title:string;url:string;country:string;organization:string;content_type:string;consulted_at:string;verification_status:string};
type Requirement={id:number;label:string;source_id:number;country:string;visa_type:string;valid_from:string;valid_until:string|null;version:number;active:boolean};
export default function AdminRules(){
  const [sources,setSources]=useState<Source[]>([]);
  const [reqs,setReqs]=useState<Requirement[]>([]);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const {showToast}=useToast();
  const {t}=useLocale();
  const load=useCallback(async()=>{
    setLoading(true);
    try{
      const [s,r]=await Promise.all([
        authedFetch(`${API_URL}/api/registry/sources`).then(r=>r.ok?r.json():Promise.reject()),
        authedFetch(`${API_URL}/api/registry/requirements`).then(r=>r.ok?r.json():Promise.reject())
      ]);
      setSources(s);setReqs(r);
    }catch{setError("Accès refusé ou erreur API");}
    finally{setLoading(false);}
  },[]);
  useEffect(()=>{load();},[load]);
  async function createSource(form:any){
    const res=await authedFetch(`${API_URL}/api/registry/sources`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(form)});
    if(res.ok){showToast("Source créée","success");load();}
    else{const e=await res.json();showToast(e.detail||"Échec","error");}
  }
  async function createRequirement(form:any){
    const res=await authedFetch(`${API_URL}/api/registry/requirements`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(form)});
    if(res.ok){showToast("Exigence créée (inactive)","success");load();}
    else{const e=await res.json();showToast(e.detail||"Échec","error");}
  }
  async function validateRequirement(id:number){
    const res=await authedFetch(`${API_URL}/api/rules-admin/requirements/${id}/validate`,{method:"POST"});
    if(res.ok){showToast("Exigence validée","success");load();}
    else{showToast("Échec de la validation","error");}
  }
  async function deactivateRequirement(id:number){
    const res=await authedFetch(`${API_URL}/api/rules-admin/requirements/${id}/deactivate`,{method:"POST"});
    if(res.ok){showToast("Exigence désactivée","success");load();}
    else{showToast("Échec","error");}
  }
  if(loading) return <Loader/>;
  if(error) return <div className="alert-warning">{error}</div>;
  return(<div className="space-y-6">
    <h1 className="text-2xl font-bold">Gestion des règles et sources</h1>
    {/* Sources */}
    <div className="card space-y-4">
      <h2 className="text-xl font-bold">Sources officielles</h2>
      <SourceForm onSubmit={createSource}/>
      <div className="space-y-2">
        {sources.map(s=>(<div key={s.id} className="border rounded p-3 flex justify-between items-center">
          <div><p className="font-medium">{s.title}</p><p className="text-sm text-gray-600">{s.country} — {s.organization}</p></div>
          <span className={`text-sm px-2 py-1 rounded ${s.verification_status==="verified"?"bg-success-light text-success":"bg-warning-light text-warning"}`}>{s.verification_status}</span>
        </div>))}
      </div>
    </div>
    {/* Requirements */}
    <div className="card space-y-4">
      <h2 className="text-xl font-bold">Exigences de checklist</h2>
      <RequirementForm sources={sources} onSubmit={createRequirement}/>
      <div className="space-y-2">
        {reqs.map(r=>(<div key={r.id} className="border rounded p-3 flex justify-between items-center">
          <div><p className="font-medium">{r.label}</p><p className="text-sm text-gray-600">{r.country} — {r.visa_type} — v{r.version}</p></div>
          <div className="flex gap-2">
            <span className={`text-sm px-2 py-1 rounded ${r.active?"bg-success-light text-success":"bg-warning-light text-warning"}`}>{r.active?"Active":"Inactive"}</span>
            {!r.active && <button onClick={()=>validateRequirement(r.id)} className="btn-primary text-sm">Valider</button>}
            {r.active && <button onClick={()=>deactivateRequirement(r.id)} className="btn-secondary text-sm">Désactiver</button>}
          </div>
        </div>))}
      </div>
    </div>
  </div>);
}
function SourceForm({onSubmit}:{onSubmit:(f:any)=>void}){
  const [form,setForm]=useState({title:"",url:"",country:"",organization:"",content_type:"page",consulted_at:new Date().toISOString().slice(0,10)});
  return(<div className="space-y-2 border rounded p-3">
    <input className="input" placeholder="Titre" value={form.title} onChange={e=>setForm({...form,title:e.target.value})}/>
    <input className="input" placeholder="URL" value={form.url} onChange={e=>setForm({...form,url:e.target.value})}/>
    <input className="input" placeholder="Pays" value={form.country} onChange={e=>setForm({...form,country:e.target.value})}/>
    <input className="input" placeholder="Organisme" value={form.organization} onChange={e=>setForm({...form,organization:e.target.value})}/>
    <input className="input" type="date" value={form.consulted_at} onChange={e=>setForm({...form,consulted_at:e.target.value})}/>
    <button onClick={()=>onSubmit(form)} className="btn-primary">Créer la source</button>
  </div>);
}
function RequirementForm({sources,onSubmit}:{sources:Source[],onSubmit:(f:any)=>void}){
  const [form,setForm]=useState({label:"",source_id:0,country:"",visa_type:"short_stay",valid_from:new Date().toISOString().slice(0,10)});
  return(<div className="space-y-2 border rounded p-3">
    <input className="input" placeholder="Label de l'exigence" value={form.label} onChange={e=>setForm({...form,label:e.target.value})}/>
    <select className="input" value={form.source_id} onChange={e=>setForm({...form,source_id:Number(e.target.value)})}>
      <option value={0}>Choisir une source vérifiée</option>
      {sources.filter(s=>s.verification_status==="verified").map(s=>(<option key={s.id} value={s.id}>{s.title}</option>))}
    </select>
    <input className="input" placeholder="Pays" value={form.country} onChange={e=>setForm({...form,country:e.target.value})}/>
    <input className="input" placeholder="Type de visa" value={form.visa_type} onChange={e=>setForm({...form,visa_type:e.target.value})}/>
    <input className="input" type="date" value={form.valid_from} onChange={e=>setForm({...form,valid_from:e.target.value})}/>
    <button onClick={()=>onSubmit(form)} className="btn-primary">Créer l'exigence</button>
  </div>);
}
