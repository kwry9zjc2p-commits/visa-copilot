"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { loginOrRegister, verifyMfa } from "../../lib/auth";
export default function Login(){
  const [email,setEmail]=useState("");const [password,setPassword]=useState("");const [error,setError]=useState("");const [mfa,setMfa]=useState(false);const [code,setCode]=useState("");
  const router=useRouter();
  async function submit(mode:string){
    setError("");
    const result=await loginOrRegister(mode,email,password);
    if(typeof result==="object" && result.mfa_required){setMfa(true);return;}
    if(!result){setError("Échec de l'authentification");return;}
    router.push("/");
  }
  async function handleVerify(){
    const ok=await verifyMfa(email,code);
    if(!ok){setError("Code invalide");return;}
    router.push("/");
  }
  return(<div className="bg-white p-6 rounded-lg shadow space-y-4 max-w-sm mx-auto">
    <h1 className="text-xl font-bold">{mfa?"Vérification MFA":"Connexion"}</h1>
    {!mfa && (<>
      <input className="w-full border rounded p-2" value={email} onChange={e=>setEmail(e.target.value)} placeholder="Email"/>
      <input className="w-full border rounded p-2" type="password" value={password} onChange={e=>setPassword(e.target.value)} placeholder="Mot de passe"/>
      <div className="flex gap-2">
        <button onClick={()=>submit("login")} className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">Connexion</button>
        <button onClick={()=>submit("register")} className="bg-gray-200 px-4 py-2 rounded hover:bg-gray-300">Inscription</button>
      </div>
    </>)}
    {mfa && (<>
      <input className="w-full border rounded p-2" value={code} onChange={e=>setCode(e.target.value)} placeholder="Code à 6 chiffres"/>
      <button onClick={handleVerify} className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 w-full">Vérifier</button>
    </>)}
    {error && <p className="text-red-600 text-sm">{error}</p>}
  </div>);
}
