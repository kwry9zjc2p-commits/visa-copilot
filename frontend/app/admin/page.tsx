"use client";
import { useState, useEffect } from "react";
import { authedFetch } from "../../lib/auth";
import { useToast } from "../../context/ToastContext";
import { Loader } from "../../components/Loader";
import { API_URL } from "../../lib/api";
export default function Admin(){
  const [users,setUsers]=useState<any[]>([]);
  const [apps,setApps]=useState<any[]>([]);
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(false);
  const [busyId,setBusyId]=useState<number|null>(null);
  const {showToast}=useToast();
  useEffect(()=>{ load(); },[]);
  async function load(){
    setLoading(true);setError("");
    try{
      const [u,a]=await Promise.all([
        authedFetch(`${API_URL}/api/admin/users`).then(r=>r.ok?r.json():Promise.reject()),
        authedFetch(`${API_URL}/api/admin/applications`).then(r=>r.ok?r.json():Promise.reject())
      ]);
      setUsers(u.items);setApps(a.items);
    }catch{setError("Accès refusé ou service indisponible. Vérifiez vos droits puis réessayez.");}
    finally{setLoading(false);}
  }
  async function toggleAdmin(id:number){
    setBusyId(id);
    try{
      const res=await authedFetch(`${API_URL}/api/admin/users/${id}/toggle_admin`,{method:"POST"});
      if(!res.ok) throw new Error("toggle_failed");
      showToast("Rôle mis à jour","success");
      await load();
    }catch{showToast("Action échouée","error");}
    finally{setBusyId(null);}
  }
  return(<div className="space-y-6">
    <h1 className="text-2xl font-bold">Espace Admin</h1>
    <a href="/admin/rules" className="link">Gérer les règles et sources</a>
    {loading && <Loader/>}
    {error && <div role="alert" className="alert-error">{error}</div>}
    <div className="bg-white p-4 sm:p-6 rounded-lg shadow">
      <h2 className="font-semibold mb-3">Utilisateurs</h2>
      <div className="sm:hidden space-y-3">
        {users.map(u=>(<div key={u.id} className="border rounded p-3 flex justify-between items-center">
          <div><p className="font-medium break-all">{u.email}</p><p className="text-sm text-gray-600">{u.is_admin?"Admin":"Utilisateur"}</p></div>
          <button onClick={()=>toggleAdmin(u.id)} disabled={busyId===u.id} className="bg-blue-600 text-white px-3 py-1 rounded text-sm hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed">{busyId===u.id?"...":(u.is_admin?"Rétrograder":"Promouvoir")}</button>
        </div>))}
      </div>
      <div className="hidden sm:block overflow-x-auto">
        <table className="w-full text-sm min-w-[400px]"><thead><tr className="border-b"><th className="text-left p-2">Email</th><th className="text-left p-2">Rôle</th><th className="text-left p-2">Action</th></tr></thead><tbody>{users.map(u=><tr key={u.id} className="border-b"><td className="p-2 break-all">{u.email}</td><td className="p-2">{u.is_admin?"Admin":"Utilisateur"}</td><td className="p-2"><button onClick={()=>toggleAdmin(u.id)} disabled={busyId===u.id} className="bg-blue-600 text-white px-3 py-1 rounded text-sm hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed">{busyId===u.id?"...":(u.is_admin?"Rétrograder":"Promouvoir")}</button></td></tr>)}</tbody></table>
      </div>
    </div>
    <div className="bg-white p-4 sm:p-6 rounded-lg shadow">
      <h2 className="font-semibold mb-3">Demandes de visa</h2>
      <div className="sm:hidden space-y-3">
        {apps.map(a=>(<div key={a.id} className="border rounded p-3"><p className="font-medium">{a.nationality} → {a.destination}</p><p className="text-sm text-gray-600">Statut : {a.status}</p></div>))}
      </div>
      <div className="hidden sm:block overflow-x-auto">
        <table className="w-full text-sm min-w-[400px]"><thead><tr className="border-b"><th className="text-left p-2">Nationalité</th><th className="text-left p-2">Destination</th><th className="text-left p-2">Statut</th></tr></thead><tbody>{apps.map(a=><tr key={a.id} className="border-b"><td className="p-2">{a.nationality}</td><td className="p-2">{a.destination}</td><td className="p-2">{a.status}</td></tr>)}</tbody></table>
      </div>
    </div>
  </div>);
}
