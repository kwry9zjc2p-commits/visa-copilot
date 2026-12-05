"use client";
import { useState, useRef } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { useToast } from "../context/ToastContext";
export function FileUpload({onUploaded}:{onUploaded?:(docId:string)=>void}){
  const [file,setFile]=useState<File|null>(null);
  const [progress,setProgress]=useState(0);
  const [uploading,setUploading]=useState(false);
  const [dragOver,setDragOver]=useState(false);
  const [error,setError]=useState("");
  const [analysis,setAnalysis]=useState<any>(null);
  const [analyzing,setAnalyzing]=useState(false);
  const xhrRef=useRef<XMLHttpRequest|null>(null);
  const {showToast}=useToast();
  const ACCEPT=".pdf,.jpg,.jpeg,.png";
  const MAX_SIZE=10*1024*1024;
  function validate(f:File){
    const ext="."+f.name.split(".").pop()?.toLowerCase();
    if(!ACCEPT.split(",").includes(ext)){setError("Format non accepté. Utilisez PDF, JPG ou PNG.");return false;}
    if(f.size>MAX_SIZE){setError("Fichier trop volumineux (max 10 Mo).");return false;}
    return true;
  }
  function handleDrop(e:React.DragEvent){
    e.preventDefault();setDragOver(false);
    const f=e.dataTransfer.files?.[0];
    if(f&&validate(f)) setFile(f);
  }
  function handleUpload(){
    if(!file) return;
    setUploading(true);setProgress(0);setError("");setAnalysis(null);
    const fd=new FormData();fd.append("file",file);
    const xhr=new XMLHttpRequest();
    xhrRef.current=xhr;
    xhr.open("POST",`${API_URL}/api/documents/upload`);
    xhr.withCredentials=true;
    xhr.upload.onprogress=(e)=>{if(e.lengthComputable) setProgress(Math.round(e.loaded/e.total*100));};
    xhr.onload=async()=>{
      setUploading(false);
      if(xhr.status===200){
        showToast("Document importé","success");
        const doc=JSON.parse(xhr.responseText);
        if(onUploaded) onUploaded(doc.id);
        // Lancer l'analyse
        setAnalyzing(true);
        const res=await authedFetch(`${API_URL}/api/documents/analyze/${doc.id}`,{method:"POST"});
        setAnalyzing(false);
        if(res.ok){setAnalysis(await res.json());}
        else{setError("L'analyse n'a pas pu être effectuée.");}
        setFile(null);
      } else {
        try{const err=JSON.parse(xhr.responseText);setError(err.detail||"Échec de l'import");}catch{setError("Échec de l'import");}
      }
    };
    xhr.onerror=()=>{setUploading(false);setError("Erreur réseau");};
    xhr.send(fd);
  }
  function handleCancel(){
    if(xhrRef.current) xhrRef.current.abort();
    setUploading(false);setProgress(0);setFile(null);
  }
  return(<div className="card space-y-4">
    <h2 className="text-xl font-bold">Déposer un document</h2>
    <div className="alert-warning text-sm">
      Avant de déposer, vérifiez que vous souhaitez partager ces données sensibles. Elles ne sont pas stockées dans votre navigateur.
    </div>
    <div
      onDragOver={e=>{e.preventDefault();setDragOver(true);}}
      onDragLeave={()=>setDragOver(false)}
      onDrop={handleDrop}
      className={`border-2 border-dashed rounded p-6 text-center ${dragOver?"border-primary bg-primary-light":"border-gray-300"}`}
    >
      <p>Glissez-déposez un fichier ici ou</p>
      <input type="file" accept={ACCEPT} onChange={e=>{const f=e.target.files?.[0];if(f&&validate(f)) setFile(f);}} className="mt-2"/>
      <p className="text-xs text-gray-500 mt-2">Formats acceptés : PDF, JPG, PNG — Max 10 Mo</p>
    </div>
    {file && (<div className="space-y-2">
      <p className="text-sm">{file.name} ({(file.size/1024/1024).toFixed(2)} Mo)</p>
      {uploading && (<div>
        <div className="w-full bg-gray-200 rounded h-2"><div className="bg-primary h-2 rounded" style={{width:`${progress}%`}}></div></div>
        <button onClick={handleCancel} className="btn-secondary mt-2">Annuler</button>
      </div>)}
      {!uploading && <button onClick={handleUpload} className="btn-primary">Importer</button>}
    </div>)}
    {analyzing && <p className="text-sm text-gray-600">Analyse en cours...</p>}
    {analysis && (<div className="space-y-2">
      <h3 className="font-semibold">Résultats à vérifier</h3>
      {analysis.fields.map((f:any,i:number)=>(<div key={i} className="border rounded p-2 text-sm">
        <span className="font-medium">{f.field} :</span> {f.value||"[non lu]"}
        {f.needs_review && <span className="ml-2 text-warning text-xs">À vérifier</span>}
      </div>))}
      {analysis.unread_fields.length>0 && <p className="text-sm text-warning">Champs non lus : {analysis.unread_fields.join(", ")}</p>}
      <p className="text-xs text-gray-500">{analysis.disclaimer}</p>
    </div>)}
    {error && <p className="text-danger text-sm">{error}</p>}
  </div>);
}
