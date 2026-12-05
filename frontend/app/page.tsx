"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { useToast } from "../context/ToastContext";
import { useLocale } from "../context/LocaleContext";
import { Checklist } from "../components/Checklist";
import { FileUpload } from "../components/FileUpload";
const STEPS=["Destination","Motif et durée","Nationalité et résidence","Récapitulatif"];
export default function Home(){
  const [step,setStep]=useState(0);
  const [destination,setDestination]=useState("");
  const [purpose,setPurpose]=useState("");
  const [duration,setDuration]=useState("");
  const [nationality,setNationality]=useState("");
  const [residence,setResidence]=useState("");
  const [errors,setErrors]=useState<any>({});
  const [submitting,setSubmitting]=useState(false);
  const [createdId,setCreatedId]=useState<number|null>(null);
  const [uploadedDocId,setUploadedDocId]=useState<string|null>(null);
  const router=useRouter();
  const {showToast}=useToast();
  const {t,dir}=useLocale();
  function validate(){
    const e:any={};
    if(step===0 && !destination) e.destination="Veuillez indiquer la destination.";
    if(step===1){
      if(!purpose) e.purpose="Veuillez indiquer le motif du séjour.";
      if(!duration) e.duration="Veuillez indiquer la durée prévue.";
    }
    if(step===2){
      if(!nationality) e.nationality="Veuillez indiquer votre nationalité.";
      if(!residence) e.residence="Veuillez indiquer votre pays de résidence.";
    }
    setErrors(e);
    return Object.keys(e).length===0;
  }
  function next(){
    if(validate()) setStep(s=>Math.min(s+1,STEPS.length-1));
  }
  function back(){ setStep(s=>Math.max(s-1,0)); }
  async function submit(){
    setSubmitting(true);
    const res=await authedFetch(`${API_URL}/api/visas/`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({nationality,destination,visa_type:"short_stay",purpose})});
    setSubmitting(false);
    if(res.ok){const data=await res.json();setCreatedId(data.id);showToast("Dossier créé","success");}
    else{showToast("Échec de la création","error");}
  }
  return(<div className="space-y-8">
    {/* Hero */}
    <section className="text-center space-y-4">
      <h1 className="text-3xl font-bold text-gray-800">{t("home.title")}</h1>
      <p className="text-gray-600 max-w-xl mx-auto">{t("home.subtitle")}</p>
      <button onClick={()=>setStep(0)} className="btn-primary">{t("home.cta")}</button>
    </section>
    {/* {t("home.disclaimer.title")} */}
    <section className="alert-warning">
      <h2 className="font-semibold mb-2">{t("home.disclaimer.title")}</h2>
      <ul className="list-disc pl-5 text-sm">
        <li>{t("home.disclaimer.1")}</li>
        <li>{t("home.disclaimer.2")}</li>
        <li>{t("home.disclaimer.3")}</li>
      </ul>
    </section>
    {createdId && (<Checklist applicationId={createdId} destination={destination} visaType="short_stay"/>)}
    <FileUpload onUploaded={(id)=>setUploadedDocId(id)}/>
    {/* Wizard */}
    {step<STEPS.length && (<section className="card space-y-4">
      <div className="flex items-center gap-2">
        {STEPS.map((s,i)=>(<div key={i} className={`w-3 h-3 rounded-full ${i<=step?"bg-primary":"bg-gray-300"}`}></div>))}
        <span className="text-sm text-gray-600">Étape {step+1}/{STEPS.length}</span>
      </div>
      <h2 className="text-xl font-bold">{STEPS[step]}</h2>
      {step===0 && (<div>
        <label htmlFor="destination" className="block text-sm font-medium mb-1">{t("wizard.destination")}</label>
        <input id="destination" className="input" value={destination} onChange={e=>setDestination(e.target.value)} placeholder="Ex. France"/>
        {errors.destination && <p className="text-danger text-sm mt-1">{errors.destination}</p>}
      </div>)}
      {step===1 && (<div className="space-y-4">
        <div>
          <label htmlFor="purpose" className="block text-sm font-medium mb-1">{t("wizard.purpose")}</label>
          <input id="purpose" className="input" value={purpose} onChange={e=>setPurpose(e.target.value)} placeholder="Ex. tourisme"/>
          {errors.purpose && <p className="text-danger text-sm mt-1">{errors.purpose}</p>}
        </div>
        <div>
          <label htmlFor="duration" className="block text-sm font-medium mb-1">{t("wizard.duration")}</label>
          <input id="duration" className="input" value={duration} onChange={e=>setDuration(e.target.value)} placeholder="Ex. 15 jours"/>
          {errors.duration && <p className="text-danger text-sm mt-1">{errors.duration}</p>}
        </div>
      </div>)}
      {step===2 && (<div className="space-y-4">
        <div>
          <label htmlFor="nationality" className="block text-sm font-medium mb-1">{t("wizard.nationality")}</label>
          <input id="nationality" className="input" value={nationality} onChange={e=>setNationality(e.target.value)} placeholder="Ex. Tunisienne"/>
          {errors.nationality && <p className="text-danger text-sm mt-1">{errors.nationality}</p>}
        </div>
        <div>
          <label htmlFor="residence" className="block text-sm font-medium mb-1">{t("wizard.residence")}</label>
          <input id="residence" className="input" value={residence} onChange={e=>setResidence(e.target.value)} placeholder="Ex. Tunisie"/>
          {errors.residence && <p className="text-danger text-sm mt-1">{errors.residence}</p>}
        </div>
      </div>)}
      {step===3 && (<div className="space-y-2">
        <p><strong>Destination :</strong> {destination}</p>
        <p><strong>Motif :</strong> {purpose}</p>
        <p><strong>Durée :</strong> {duration}</p>
        <p><strong>Nationalité :</strong> {nationality}</p>
        <p><strong>Résidence :</strong> {residence}</p>
        <p className="text-sm text-gray-600">Vérifiez les informations avant confirmation. Aucun verdict d'admissibilité n'est affiché.</p>
      </div>)}
      <div className="flex gap-3">
        {step>0 && <button onClick={back} className="btn-secondary">{t("wizard.back")}</button>}
        {step<STEPS.length-1 && <button onClick={next} className="btn-primary">{t("wizard.next")}</button>}
        {step===STEPS.length-1 && <button onClick={submit} disabled={submitting} className="btn-primary">{submitting?"Création...":"Confirmer et créer le dossier"}</button>}
      </div>
    </section>)}
  </div>);
}
